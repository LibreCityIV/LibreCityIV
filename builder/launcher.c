/* Standalone Windows x64 entry point. No host Python, shell or C runtime. */
typedef unsigned long DWORD;
typedef __WCHAR_TYPE__ WCHAR;
typedef const WCHAR *Text;
typedef void *Handle;

typedef struct {
    DWORD size;
    WCHAR *reserved, *desktop, *title;
    DWORD x, y, width, height, columns, rows, attributes, flags;
    unsigned short show, reserved_size;
    void *reserved_data;
    Handle input, output, error;
} Startup;
typedef struct {
    Handle process, thread;
    DWORD pid, tid;
} Process;
_Static_assert(sizeof(Startup) == 104 && sizeof(Process) == 24, "Win64 ABI");

#define API __declspec(dllimport)
API DWORD GetModuleFileNameW(Handle, WCHAR *, DWORD);
API DWORD GetFileAttributesW(Text);
API int SetEnvironmentVariableW(Text, Text);
API DWORD GetLastError(void);
API int CreateProcessW(Text, WCHAR *, void *, void *, int, DWORD, void *, Text, Startup *, Process *);
API DWORD WaitForSingleObject(Handle, DWORD);
API int GetExitCodeProcess(Handle, DWORD *);
API int CloseHandle(Handle);
API int MessageBoxW(Handle, Text, Text, unsigned);
API __declspec(noreturn) void ExitProcess(DWORD);

enum { LIMIT = 32768 }; /* CreateProcessW command length, including the terminator. */
static WCHAR folder[LIMIT], python[LIMIT], script[LIMIT], command[LIMIT];
static Startup startup;
static Process child;

static _Noreturn void fail(Text message) {
    MessageBoxW(0, message, L"LibreCity IV Builder", 0x10 /* MB_ICONERROR */);
    ExitProcess(1);
}

static void append(WCHAR *buffer, Text text) {
    DWORD i = 0;
    while (buffer[i]) ++i;
    while (*text) {
        if (i == LIMIT - 1) fail(L"Move the Builder to a shorter path.");
        buffer[i++] = *text++;
    }
    buffer[i] = 0;
}

static int is_file(Text path) {
    DWORD attributes = GetFileAttributesW(path);
    return attributes != 0xffffffff && !(attributes & 0x10 /* FILE_ATTRIBUTE_DIRECTORY */);
}

static void clear(Text name) {
    if (!SetEnvironmentVariableW(name, 0) && GetLastError() != 203 /* ERROR_ENVVAR_NOT_FOUND */)
        fail(L"Could not prepare the Builder environment.");
}

void start(void) {
    DWORD n = GetModuleFileNameW(0, folder, LIMIT);
    if (!n || n >= LIMIT) fail(L"Cannot locate the Builder folder.");
    while (n && folder[n - 1] != L'\\') --n;
    if (!n) fail(L"Cannot locate the Builder folder.");
    folder[n] = 0;
    append(python, folder);
    append(python, L"python\\pythonw.exe");
    append(script, folder);
    append(script, L"app\\main.py");
    if (!is_file(python) || !is_file(script))
        fail(L"Extract the complete Builder archive before opening it.");

    clear(L"TCL_LIBRARY");
    clear(L"TK_LIBRARY");
    clear(L"LIBCAPSTONE_PATH");
    append(command, L"\"");
    append(command, python);
    append(command, L"\" -I -B -X utf8 \"");
    append(command, script);
    append(command, L"\"");

    startup.size = sizeof(startup);
    if (!CreateProcessW(python, command, 0, 0, 0, 0x08000000 /* CREATE_NO_WINDOW */,
                        0, folder, &startup, &child))
        fail(L"Cannot start the bundled Python runtime.");
    CloseHandle(child.thread);
    DWORD code;
    if (WaitForSingleObject(child.process, 0xffffffff) != 0 ||
        !GetExitCodeProcess(child.process, &code))
        fail(L"Cannot read the Builder exit status.");
    CloseHandle(child.process);
    if (code) MessageBoxW(0, L"Builder closed unexpectedly.", L"LibreCity IV Builder", 0x10);
    ExitProcess(code);
}
