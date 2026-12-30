// Look up Resources relative to the app even when Launch Services relocates it.
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdlib.h>
#include <unistd.h>

int main(void) {
    char executable[PATH_MAX], location[PATH_MAX];
    uint32_t size = sizeof executable;
    if (_NSGetExecutablePath(executable, &size) || !realpath(executable, location)
        || chdir(dirname(location)) || chdir("../Resources"))
        return 1;

    unsetenv("TCL_LIBRARY");
    unsetenv("TK_LIBRARY");
    unsetenv("LIBCAPSTONE_PATH");
    unsetenv("PYTHONHOME");
    unsetenv("PYTHONPATH");
    execl("./python/bin/python3", "./python/bin/python3", "-I", "-B", "-X", "utf8",
          "./app/main.py", (char *)NULL);
    return 1;
}
