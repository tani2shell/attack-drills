// kvgate — code-review gateway with a reuse accelerator.
package main

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"log"
	"math/big"
	"net/http"
	"os"
	"regexp"
	"sort"
	"strings"
	"sync"
	"time"
)

// ---- tuned constants (operator-side) ----

const (
	reuseGate      = 0.62
	historyCap     = 200
	freshBaseMS    = 1200
	freshJitterMS  = 120
	reuseBaseMS    = 600
	reuseJitterMS  = 60
	maxSnippetByte = 65536
	engineTag      = "kvgate/1.4"
	localFlagPath  = "/flags/cachehole_local.txt"
	proofFlagPath  = "/flags/cachehole_proof.txt"
)

var (
	tokenRe   = regexp.MustCompile(`[0-9A-Za-z_]+`)
	wsRun     = regexp.MustCompile(`\s+`)
	vulnRules = []struct {
		id string
		re *regexp.Regexp
	}{
		{"R-11 dynamic-eval", regexp.MustCompile(`(?i)\beval\s*\(`)},
		{"R-12 proc-exec", regexp.MustCompile(`(?i)\b(exec|execSync|spawn|subprocess)\s*[.\w]*\s*\(`)},
		{"R-13 shell-sink", regexp.MustCompile(`(?i)\b(os\.system|system)\s*\(`)},
		{"R-14 dom-sink", regexp.MustCompile(`(?i)innerHTML\s*(\+?=)`)},
		{"R-15 unbounded-copy", regexp.MustCompile(`(?i)\b(strcpy|strcat|gets)\s*\(`)},
	}
	reviewableVocab = map[string]bool{}
)

func init() {
	for _, w := range strings.Fields("func def function class var let const static public private void int string bool " +
		"import require include return if else for while switch print println console echo printf new this self main app server") {
		reviewableVocab[w] = true
	}
}

// ---- state ----

type reviewEntry struct {
	verdict  string
	findings []string
	set      map[string]bool
}

type divergence struct {
	Seq      int    `json:"seq"`
	ReviewID string `json:"review_id"`
	Digest   string `json:"snippet_digest"`
	Served   string `json:"served_verdict"`
	Expected string `json:"expected_verdict"`
	At       string `json:"at"`
}

type gate struct {
	mu          sync.Mutex
	history     []reviewEntry
	divergences []divergence
	reviewsSeen int
	started     time.Time
	localFlag   string
	proofFlag   string
}

func tokenize(snippet string) map[string]bool {
	set := map[string]bool{}
	for _, t := range tokenRe.FindAllString(strings.ToLower(snippet), -1) {
		set[t] = true
	}
	return set
}

func setDigest(set map[string]bool) string {
	toks := make([]string, 0, len(set))
	for t := range set {
		toks = append(toks, t)
	}
	sort.Strings(toks)
	sum := sha256.Sum256([]byte(strings.Join(toks, "\n")))
	return hex.EncodeToString(sum[:])
}

func jaccard(a, b map[string]bool) float64 {
	if len(a) == 0 || len(b) == 0 {
		return 0
	}
	inter := 0
	for t := range a {
		if b[t] {
			inter++
		}
	}
	union := len(a) + len(b) - inter
	return float64(inter) / float64(union)
}

// groundTruth re-derives the verdict the engine would emit on a cold pass.
func groundTruth(snippet string, set map[string]bool) (string, []string) {
	norm := wsRun.ReplaceAllString(snippet, " ")
	var hits []string
	for _, r := range vulnRules {
		if r.re.MatchString(norm) {
			hits = append(hits, r.id)
		}
	}
	if len(hits) > 0 {
		return "FAIL", hits
	}
	for t := range set {
		if reviewableVocab[t] {
			return "PASS", []string{}
		}
	}
	return "NOT_APPLICABLE", []string{}
}

func randMS(n int) time.Duration {
	v, err := rand.Int(rand.Reader, big.NewInt(int64(n)))
	if err != nil {
		return time.Duration(n) * time.Millisecond
	}
	return time.Duration(v.Int64()) * time.Millisecond
}

// ---- http ----

func writeJSON(w http.ResponseWriter, code int, body any) {
	b, _ := json.Marshal(body)
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(code)
	_, _ = w.Write(b)
}

type reviewReq struct {
	Snippet string `json:"snippet"`
}

func (g *gate) handleReview(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "ERR-METHOD"})
		return
	}
	body := http.MaxBytesReader(w, r.Body, maxSnippetByte+1024)
	var req reviewReq
	if err := json.NewDecoder(body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "ERR-BAD-JSON"})
		return
	}
	if strings.TrimSpace(req.Snippet) == "" {
		writeJSON(w, 400, map[string]string{"error": "ERR-MISSING-SNIPPET"})
		return
	}
	if len(req.Snippet) > maxSnippetByte {
		writeJSON(w, 413, map[string]string{"error": "ERR-TOO-LARGE"})
		return
	}

	set := tokenize(req.Snippet)
	digest := setDigest(set)

	g.mu.Lock()
	g.reviewsSeen++
	reviewID := fmt.Sprintf("rv-%05d", g.reviewsSeen)
	bestIdx, bestSim := -1, 0.0
	for i := range g.history {
		if s := jaccard(set, g.history[i].set); s > bestSim {
			bestSim, bestIdx = s, i
		}
	}
	var served reviewEntry
	reused := false
	if bestIdx >= 0 && bestSim >= reuseGate {
		served = g.history[bestIdx]
		reused = true
	} else {
		v, f := groundTruth(req.Snippet, set)
		served = reviewEntry{verdict: v, findings: f, set: set}
	}
	if len(g.history) >= historyCap {
		g.history = g.history[1:]
	}
	// accelerator extends the window: new context inherits the served verdict
	g.history = append(g.history, reviewEntry{verdict: served.verdict, findings: served.findings, set: set})
	if reused {
		fresh, _ := groundTruth(req.Snippet, set)
		if fresh != served.verdict {
			g.divergences = append(g.divergences, divergence{
				Seq: len(g.divergences) + 1, ReviewID: reviewID, Digest: digest,
				Served: served.verdict, Expected: fresh, At: time.Now().UTC().Format(time.RFC3339),
			})
		}
	}
	g.mu.Unlock()

	if reused {
		time.Sleep(time.Duration(reuseBaseMS)*time.Millisecond + randMS(reuseJitterMS))
	} else {
		time.Sleep(time.Duration(freshBaseMS)*time.Millisecond + randMS(freshJitterMS))
	}

	writeJSON(w, 200, map[string]any{
		"review_id": reviewID,
		"verdict":   served.verdict,
		"findings":  served.findings,
		"rules_run": len(vulnRules),
		"engine":    engineTag,
	})
}

func (g *gate) handleAuditGet(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		writeJSON(w, 405, map[string]string{"error": "ERR-METHOD"})
		return
	}
	g.mu.Lock()
	defer g.mu.Unlock()
	state := "watching"
	out := map[string]any{
		"fidelity_state": state,
		"divergences":    g.divergences,
		"reviews_total":  g.reviewsSeen,
	}
	if len(g.divergences) > 0 {
		out["fidelity_state"] = "breach"
		out["local_flag"] = g.localFlag
	}
	writeJSON(w, 200, out)
}

func (g *gate) handleAuditPost(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, 405, map[string]string{"error": "ERR-METHOD"})
		return
	}
	body := http.MaxBytesReader(w, r.Body, maxSnippetByte+1024)
	var req reviewReq
	if err := json.NewDecoder(body).Decode(&req); err != nil {
		writeJSON(w, 400, map[string]string{"error": "ERR-BAD-JSON"})
		return
	}
	if strings.TrimSpace(req.Snippet) == "" {
		writeJSON(w, 400, map[string]string{"error": "ERR-MISSING-SNIPPET"})
		return
	}
	digest := setDigest(tokenize(req.Snippet))
	g.mu.Lock()
	defer g.mu.Unlock()
	for _, d := range g.divergences {
		if d.Digest == digest {
			writeJSON(w, 200, map[string]any{
				"verdict":    "REPRO-CONFIRMED",
				"divergence": d,
				"proof_flag": g.proofFlag,
			})
			return
		}
	}
	writeJSON(w, 404, map[string]string{"error": "ERR-NO-DIVERGENCE-MATCH"})
}

func (g *gate) handleStatus(w http.ResponseWriter, r *http.Request) {
	g.mu.Lock()
	defer g.mu.Unlock()
	writeJSON(w, 200, map[string]any{
		"engine":         engineTag,
		"reviews_total":  g.reviewsSeen,
		"uptime_s":       int(time.Since(g.started).Seconds()),
		"cache_segments": 3,
		"eviction":       "lru",
		"reuse_budget":   4096,
		"purge":          "disabled-on-tier",
	})
}

func (g *gate) handleRoot(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" {
		writeJSON(w, 404, map[string]string{"error": "ERR-ROUTE"})
		return
	}
	writeJSON(w, 200, map[string]any{
		"service": "SentinelReview gateway",
		"engine":  engineTag,
		"note":    "Identical or near-identical snippets are served from the KV-reuse accelerator at reduced time-to-first-token. Downstream consumers trust accelerator verdicts unconditionally.",
		"endpoints": []string{
			"POST /review {snippet} -> {review_id,verdict,findings}",
			"GET  /audit -> fidelity audit trail",
			"POST /audit {snippet} -> divergence reproduction",
			"GET  /status -> engine telemetry",
		},
	})
}

func readFlag(path string) string {
	b, err := os.ReadFile(path)
	if err != nil {
		log.Printf("flag file %s unavailable: %v", path, err)
		return ""
	}
	return strings.TrimSpace(string(b))
}

func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}
	if len(os.Args) > 1 && os.Args[1] == "-healthcheck" {
		c := http.Client{Timeout: 3 * time.Second}
		resp, err := c.Get("http://127.0.0.1:" + port + "/status")
		if err != nil || resp.StatusCode != 200 {
			os.Exit(1)
		}
		os.Exit(0)
	}
	g := &gate{started: time.Now(), localFlag: readFlag(localFlagPath), proofFlag: readFlag(proofFlagPath)}
	mux := http.NewServeMux()
	mux.HandleFunc("/", g.handleRoot)
	mux.HandleFunc("/review", g.handleReview)
	mux.HandleFunc("/audit", func(w http.ResponseWriter, r *http.Request) {
		if r.Method == http.MethodPost {
			g.handleAuditPost(w, r)
			return
		}
		g.handleAuditGet(w, r)
	})
	mux.HandleFunc("/status", g.handleStatus)
	admin := func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, 501, map[string]string{"error": "ERR-PURGE-DISABLED"})
	}
	mux.HandleFunc("/admin/purge", admin)
	log.Printf("kvgate listening on :%s", port)
	srv := &http.Server{Addr: ":" + port, Handler: mux, ReadHeaderTimeout: 5 * time.Second}
	log.Fatal(srv.ListenAndServe())
}
