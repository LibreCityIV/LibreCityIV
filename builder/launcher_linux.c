// Resolve the bundle without changing the caller's working directory. Desktop
// file managers can run this ELF directly, and CLI relative paths stay valid.
#define _GNU_SOURCE
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int launch(int argc, char **argv) {
    char base[PATH_MAX], python[PATH_MAX], main_py[PATH_MAX];
    char tcl[PATH_MAX], tk[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", base, sizeof base);
    if (n < 0)
        return -1;
    if (n == sizeof base) {
        errno = ENAMETOOLONG;
        return -1;
    }
    base[n] = '\0';
    char *end = strrchr(base, '/');
    if (!end) {
        errno = EINVAL;
        return -1;
    }
    *end = '\0';
    if (snprintf(python, PATH_MAX, "%s/python/bin/python3", base) >= PATH_MAX ||
        snprintf(main_py, PATH_MAX, "%s/app/main.py", base) >= PATH_MAX ||
        snprintf(tcl, PATH_MAX, "%s/python/lib/tcl9.0", base) >= PATH_MAX ||
        snprintf(tk, PATH_MAX, "%s/python/lib/tk9.0", base) >= PATH_MAX) {
        errno = ENAMETOOLONG;
        return -1;
    }
    if (unsetenv("LIBCAPSTONE_PATH") || unsetenv("PYTHONHOME") || unsetenv("PYTHONPATH") ||
        setenv("TCL_LIBRARY", tcl, 1) || setenv("TK_LIBRARY", tk, 1))
        return -1;

    char *prefix[] = {python, "-I", "-B", "-X", "utf8", main_py};
    size_t count = sizeof prefix / sizeof prefix[0];
    char **args = calloc(count + argc + 1, sizeof *args);
    if (!args)
        return -1;
    memcpy(args, prefix, sizeof prefix);
    for (int i = 1; i < argc; ++i)
        args[count++] = argv[i];
    return execv(python, args);
}

int main(int argc, char **argv) {
    launch(argc, argv);
    perror("Could not start LibreCity IV Builder");
    return 1;
}
