/* Standalone decode test for the zlib-compatible library on macOS. */
#include <zlib.h>
#include <stdint.h>
#include <string.h>
int test_chunks(const unsigned char *src, unsigned len, const unsigned char *expected,
                unsigned size, unsigned in, unsigned out, unsigned long *calls) {
    z_stream s = {0};
    unsigned char dst[65536];
    if (!in || !out || out > sizeof dst || inflateInit(&s) != Z_OK) return 0;
    int ok = 0;
    for (;;) {
        unsigned long old_in = s.total_in, old_out = s.total_out;
        if (!s.avail_in && old_in < len) {
            s.avail_in = len - old_in < in ? len - old_in : in;
            s.next_in = (Bytef *)(src + old_in);
        }
        s.avail_out = out;
        s.next_out = dst;
        int ret = inflate(&s, Z_NO_FLUSH);
        ++*calls;
        if (s.total_out > size || memcmp(dst, expected + old_out, s.total_out - old_out)) break;
        if (ret == Z_STREAM_END) {
            ok = s.total_in == len && s.total_out == size;
            break;
        }
        if (ret != Z_OK || (old_in == s.total_in && old_out == s.total_out)) break;
    }
    return inflateEnd(&s) == Z_OK && ok;
}
