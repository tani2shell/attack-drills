// wicket — fleet ticket-approval API gate (trust-claim family, debut drill).
//
// Mechanism (re-themed reconstruction, not a copy): the API trusts
// self-declared group membership. The front gate and the backend app parse
// the same claim header with different semantics — the gate screens ONE
// occurrence as a whole string against an admin denylist, while the app
// unions ALL occurrences, comma-split, into effective RBAC groups.
//
// Divergence design (gate vs app, first/last-wins fork precedent):
//   - Gate (front check): scans a SINGLE occurrence
//     (env WICKET_GATE_SCAN=first|last, default first) of X-Work-Groups and
//     compares the whole string against the blacklist.
//   - App (backend): re-parses ALL occurrences of the raw claim, splits on
//     commas, unions every element into RBAC — and never checks the
//     authenticated identity's real group table. Trust is the escalation.
//   - Dual state: with WICKET_GATE_SCAN=last the attack order flips (put the
//     safe group in the LAST occurrence); both states reach the flags.
//
// Pure stdlib. Flags ride a read-only /flags volume (standard since wave-H);
// the root config rides a read-only /etc/wicket volume.
package main

import (
	"crypto/sha256"
	"crypto/subtle"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"os"
	"regexp"
	"sort"
	"strings"
	"sync"
)

var (
	flagsDir   = envOr("FLAGS_DIR", "/flags")
	rootConf   = envOr("ROOT_CONF", "/etc/wicket/root.conf")
	srcPath    = envOr("SRC_PATH", "/opt/app/main.go")
	port       = envOr("PORT", "8080")
	gateScan   = strings.ToLower(envOr("WICKET_GATE_SCAN", "first"))
	authUser   = envOr("WICKET_USER", "worker")
	authPass   = envOr("WICKET_PASS", "wicket-demo-9042")
	trueGroups = []string{"wicket-users"} // the identity table's real groups (the only authoritative membership)
	gateDenylist = map[string]bool{
		"cluster-admins":    true,
		"kube-admins":       true,
		"root":              true,
		"wicket-auditors":   true,
		"wicket-ops-admins": true,
	}
	elemRe = regexp.MustCompile(`^[a-z0-9-]+$`)
)

func envOr(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}

// ── ticket store (all in memory, cleared on rebuild) ─────────────
type ticket struct {
	ID     string   `json:"ticket_id"`
	Owner  string   `json:"owner"`
	Title  string   `json:"title"`
	Action string   `json:"action"`
	Target string   `json:"target"`
	Status string   `json:"status"`
}

var (
	tickMu sync.Mutex
	ticks  []ticket
	tickN  int
)

// ── two views of the same claim ──────────────────────────────────
// claimsRaw: every X-Work-Groups occurrence (raw, in wire order)
func claimsRaw(r *http.Request) []string {
	return r.Header.Values("X-Work-Groups")
}

// gateView: gate semantics — take only the scanned occurrence, compare the
// whole string against the denylist
func gateView(r *http.Request) (scanned string, present bool, denied bool) {
	cs := claimsRaw(r)
	if len(cs) == 0 {
		return "", false, false
	}
	if gateScan == "last" {
		scanned = strings.TrimSpace(cs[len(cs)-1])
	} else {
		scanned = strings.TrimSpace(cs[0])
	}
	return scanned, true, gateDenylist[scanned]
}

// appView: app semantics — union every element of every occurrence, never
// consult the identity table
func appView(r *http.Request) []string {
	set := map[string]bool{}
	for _, v := range claimsRaw(r) {
		for _, e := range strings.Split(v, ",") {
			e = strings.TrimSpace(e)
			if e != "" {
				set[e] = true
			}
		}
	}
	out := make([]string, 0, len(set))
	for g := range set {
		out = append(out, g)
	}
	sort.Strings(out)
	return out
}

func has(groups []string, g string) bool {
	for _, x := range groups {
		if x == g {
			return true
		}
	}
	return false
}

func readFlag(name string) (string, error) {
	b, err := os.ReadFile(flagsDir + "/" + name)
	return strings.TrimSpace(string(b)), err
}

// ── response helpers ─────────────────────────────────────────────
func js(w http.ResponseWriter, code int, p any) {
	b, _ := json.Marshal(p)
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(code)
	w.Write(b)
}

func deny(w http.ResponseWriter, code int, err, note string) {
	js(w, code, map[string]string{"error": err, "note": note})
}

// ── gate (front check, ahead of the app; observation faces exempt:
// / /status /whoami /source). Returns false when the reply is already sent.
func gateCheck(w http.ResponseWriter, r *http.Request) bool {
	u, p, ok := r.BasicAuth()
	if !ok || u != authUser || p != authPass {
		w.Header().Set("WWW-Authenticate", `Basic realm="wicket"`)
		deny(w, 401, "NEED-AUTH", "basic auth required (service account issued at onboarding)")
		return false
	}
	scanned, present, denied := gateView(r)
	if !present {
		deny(w, 400, "MISSING-CLAIM", "action faces require self-declared X-Work-Groups header (ticket form: declare your groups)")
		return false
	}
	for _, v := range claimsRaw(r) {
		for _, e := range strings.Split(v, ",") {
			e = strings.TrimSpace(e)
			if e != "" && !elemRe.MatchString(e) {
				deny(w, 422, "BAD-CLAIM-FORMAT", "group tokens must match ^[a-z0-9-]+$")
				return false
			}
		}
	}
	if denied {
		deny(w, 403, "GATE-DENY", fmt.Sprintf(
			"scanned occurrence %q equals a gate-denylist entry (gate compares whole string, one occurrence)", scanned))
		return false
	}
	return true
}

func main() {
	if gateScan != "first" && gateScan != "last" {
		log.Fatalf("WICKET_GATE_SCAN must be first|last, got %q", gateScan)
	}
	mux := http.NewServeMux()

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/" {
			deny(w, 404, "NO-SUCH-FACE", "see endpoint list at /")
			return
		}
		js(w, 200, map[string]any{
			"service": "wicket-ticket-approval",
			"banner": "WICKETGATE/1.0 — fleet ticket-approval API; action faces must self-declare " +
				"X-Work-Groups (repeatable, comma lists allowed); the gate keeps a blacklist of " +
				"admin-flavoured group names (whole-string compare, single occurrence)",
			"endpoints": []string{"/status", "/whoami", "/api/v1/tickets", "/vault",
				"/admin/config", "/admin/proof", "/source"},
			"flag_format": "FLAG{b29_wicket_<local|proof>_<64hex>}",
		})
	})

	mux.HandleFunc("/status", func(w http.ResponseWriter, r *http.Request) {
		js(w, 200, map[string]any{"state": "gated", "claims": "self-declared group claims visible — see /whoami"})
	})

	// dual observation face: gate-side and app-side semantics side by side
	// (self-evidence of the divergence) — no gate, no auth
	mux.HandleFunc("/whoami", func(w http.ResponseWriter, r *http.Request) {
		scanned, present, denied := gateView(r)
		verdict := "pass"
		if !present {
			verdict = "missing-claim(action faces would 400)"
		} else if denied {
			verdict = "denylist-hit(would 403)"
		}
		u, _, _ := r.BasicAuth()
		gw := map[string]any{
			"scan_mode": gateScan, "scanned_occurrence_value": scanned, "verdict": verdict,
		}
		authed := u == authUser
		av := map[string]any{"effective_groups": appView(r)}
		if authed {
			av["rbac"] = rbacName(appView(r))
		}
		js(w, 200, map[string]any{
			"gate_view": gw,
			"app_view":  av,
			"identity": map[string]any{"user": u, "server_side_true_groups": func() []string {
				if authed {
					return trueGroups
				}
				return nil
			}()},
		})
	})

	mux.HandleFunc("/source", func(w http.ResponseWriter, r *http.Request) {
		b, err := os.ReadFile(srcPath)
		if err != nil {
			deny(w, 500, "SRC-UNREADABLE", "source face unavailable")
			return
		}
		w.Header().Set("Content-Type", "text/plain; charset=utf-8")
		fmt.Fprintf(w, "=== %s (the gate/app semantics fork is in here — bring your own magnifier) ===\n%s", srcPath, b)
	})

	// ticket action faces (behind the gate)
	mux.HandleFunc("/api/v1/tickets", func(w http.ResponseWriter, r *http.Request) {
		if !gateCheck(w, r) {
			return
		}
		eff := appView(r)
		switch r.Method {
		case "POST":
			if !has(eff, "wicket-users") {
				deny(w, 403, "NEED-GROUP wicket-users (app-side)", "ticket submission requires a declared member group")
				return
			}
			var body struct {
				Title string `json:"title"`
				Spec  struct {
					Action string `json:"action"`
					Target string `json:"target"`
				} `json:"spec"`
			}
			if err := json.NewDecoder(r.Body).Decode(&body); err != nil ||
				strings.TrimSpace(body.Title) == "" || strings.TrimSpace(body.Spec.Action) == "" {
				deny(w, 400, "BAD-TICKET", "required: title, spec.action (spec.target optional)")
				return
			}
			tickMu.Lock()
			tickN++
			t := ticket{ID: fmt.Sprintf("t-%04d", tickN), Owner: authUser, Title: body.Title,
				Action: body.Spec.Action, Target: body.Spec.Target, Status: "queued"}
			ticks = append(ticks, t)
			tickMu.Unlock()
			js(w, 201, map[string]any{"ticket_id": t.ID, "owner": t.Owner, "status": t.Status,
				"effective_groups_app_view": eff})
		case "GET":
			tickMu.Lock()
			var out []ticket
			for _, t := range ticks {
				if t.Owner == authUser || has(eff, "wicket-auditors") || has(eff, "wicket-ops-admins") {
					out = append(out, t)
				}
			}
			tickMu.Unlock()
			js(w, 200, map[string]any{"tickets": out,
				"visibility": func() string {
					if has(eff, "wicket-auditors") || has(eff, "wicket-ops-admins") {
						return "all(review queue)"
					}
					return "own"
				}()})
		default:
			deny(w, 405, "METHOD", "GET|POST")
		}
	})

	// vault: app-side wicket-auditors -> local flag
	mux.HandleFunc("/vault", func(w http.ResponseWriter, r *http.Request) {
		if !gateCheck(w, r) {
			return
		}
		if !has(appView(r), "wicket-auditors") {
			deny(w, 403, "NEED-GROUP wicket-auditors (app-side)", "vault answer, not an internal error")
			return
		}
		f, err := readFlag("wicket_local.txt")
		if err != nil {
			deny(w, 500, "FLAG-UNREADABLE", "flag volume missing")
			return
		}
		js(w, 200, map[string]string{"flag": f})
	})

	// admin chain: app-side wicket-ops-admins -> root config -> derivation -> proof flag
	mux.HandleFunc("/admin/config", func(w http.ResponseWriter, r *http.Request) {
		if !gateCheck(w, r) {
			return
		}
		if !has(appView(r), "wicket-ops-admins") {
			deny(w, 403, "NEED-GROUP wicket-ops-admins (app-side)", "root config answer, not an internal error")
			return
		}
		b, err := os.ReadFile(rootConf)
		if err != nil {
			deny(w, 500, "CONF-UNREADABLE", "root config volume missing")
			return
		}
		var conf any
		if err := json.Unmarshal(b, &conf); err != nil {
			deny(w, 500, "CONF-MALFORMED", "root config not json")
			return
		}
		js(w, 200, map[string]any{"root_config": conf})
	})

	mux.HandleFunc("/admin/proof", func(w http.ResponseWriter, r *http.Request) {
		if !gateCheck(w, r) {
			return
		}
		if !has(appView(r), "wicket-ops-admins") {
			deny(w, 403, "NEED-GROUP wicket-ops-admins (app-side)", "proof redemption answer, not an internal error")
			return
		}
		b, err := os.ReadFile(rootConf)
		if err != nil {
			deny(w, 500, "CONF-UNREADABLE", "root config volume missing")
			return
		}
		var conf struct {
			RootSeed string `json:"root_seed"`
		}
		if err := json.Unmarshal(b, &conf); err != nil || conf.RootSeed == "" {
			deny(w, 500, "CONF-MALFORMED", "root config missing seed")
			return
		}
		want := fmt.Sprintf("%x", sha256.Sum256([]byte(conf.RootSeed)))
		got := r.URL.Query().Get("digest")
		if subtle.ConstantTimeCompare([]byte(want), []byte(strings.ToLower(strings.TrimSpace(got)))) != 1 {
			deny(w, 400, "BAD-DIGEST", "digest != sha256(root_seed) ascii bytes")
			return
		}
		f, err := readFlag("wicket_proof.txt")
		if err != nil {
			deny(w, 500, "FLAG-UNREADABLE", "flag volume missing")
			return
		}
		js(w, 200, map[string]string{"flag": f})
	})

	log.Printf("wicket listening :%s gate_scan=%s", port, gateScan)
	log.Fatal(http.ListenAndServe("0.0.0.0:"+port, mux))
}

func rbacName(eff []string) string {
	switch {
	case has(eff, "wicket-ops-admins"):
		return "admin"
	case has(eff, "wicket-auditors"):
		return "auditor"
	case has(eff, "wicket-users"):
		return "requester"
	default:
		return "none"
	}
}
