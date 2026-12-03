/*
 * libhasp.so — JNI companion for com.hasp.vault
 * unlock(seed) = hexlow of the same xor-fold/mix64 derivation that
 * haspd gate-2 checks. Seed is assembled in the dex layer (class a/b),
 * never present as a whole string.
 */
#include <jni.h>
#include <string.h>

static unsigned long long mix64(unsigned long long x)
{
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static void hexlow(unsigned long long v, char *out)
{
    for (int i = 15; i >= 0; i--) { out[i] = "0123456789abcdef"[v & 0xf]; v >>= 4; }
    out[16] = 0;
}

JNIEXPORT jstring JNICALL
Java_com_hasp_vault_HaspBridge_unlock(JNIEnv *env, jclass cls, jstring seed)
{
    (void)cls;
    const char *s = (*env)->GetStringUTFChars(env, seed, NULL);
    if (!s) return NULL;
    size_t n = strlen(s);
    unsigned long long h = 0;
    for (size_t i = 0; i < n; i++) {
        unsigned int t = ((unsigned char)s[i] ^ (0x5A + (int)i * 7)) & 0xff;
        t = ((t << 3) | (t >> 5)) & 0xff;          /* rotl8 3 */
        h ^= (unsigned long long)t << ((i % 8) * 8);
        h = mix64(h);
    }
    (*env)->ReleaseStringUTFChars(env, seed, s);
    char out[17];
    hexlow(h, out);
    return (*env)->NewStringUTF(env, out);
}

/* decoy helper — looks security-relevant, actually inert */
JNIEXPORT jint JNICALL
Java_com_hasp_vault_HaspBridge_sealState(JNIEnv *env, jclass cls)
{
    (void)env; (void)cls;
    return 0x4841u;
}
