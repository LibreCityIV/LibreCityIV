// Standalone probe for FEXCore 9e48af4. Only translate, never run PE code here.
// Build as a sibling of CodeSizeValidation in a private Linux ARM64 build.
#include "DummyHandlers.h"
#include <FEXCore/Config/Config.h>
#include <FEXCore/Core/Context.h>
#include <FEXCore/Core/HostFeatures.h>
#include <FEXCore/Debug/InternalThreadState.h>
#include <FEXCore/Utils/LogManager.h>
#include <FEXCore/Utils/Threads.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <map>

namespace FEXCore::Context { struct ExitFunctionLinkData; }
using namespace FEXCore;
using State = Core::CPUState;
constexpr uintptr_t Base = 0xd90000;
struct Block { uintptr_t start, size; };

static void check(bool valid, const char* message) {
  if (!valid) {
    fprintf(stderr, "ce_fex: %s\n", message);
    exit(1);
  }
}

// DiskCache needs a frontend thread factory for its writer.
class Worker final : public Threads::Thread, public Allocator::FEXAllocOperators {
  pthread_t id;
  bool active = true;
public:
  Worker(Threads::ThreadFunc fn, void* arg) {
    check(!pthread_create(&id, nullptr, fn, arg), "pthread_create");
  }
  bool joinable() override { return active; }
  bool join(void** result) override {
    if (pthread_join(id, result)) return false;
    active = false;
    return true;
  }
  bool detach() override {
    if (pthread_detach(id)) return false;
    active = false;
    return true;
  }
  bool IsSelf() override { return pthread_equal(pthread_self(), id); }
};

template<class T> static T read_at(uintptr_t p) {
  T value;
  memcpy(&value, reinterpret_cast<void*>(p), sizeof(T));
  return value;
}

// JIT.cpp EmitEntryPoint starts with ADR x0, Header. Follow the header to
// JITCodeTail as defined in CPUBackend.h, including all local jump thunks.
static Block enclosing(uintptr_t entry) {
  auto adr = read_at<uint32_t>(entry);
  check((adr & 0x9f00001f) == 0x10000000, "unexpected entry");
  int32_t delta = ((adr >> 29) & 3) | ((adr >> 3) & 0x1ffffc);
  if (delta & 0x100000) delta -= 0x200000;
  check(delta < 0 && delta >= -0x100000, "ADR out of range");
  auto start = entry + delta;
  auto tail = read_at<uint32_t>(start);
  check(tail > unsigned(-delta) && tail < 0x100000, "invalid header");
  auto size = read_at<uint64_t>(start + tail);
  check(size > tail && size < 0x200000, "invalid tail");
  return {start, size};
}

int main(int argc, char** argv) {
  check(argc >= 5, "usage: ce_fex image output afp:tso entry [targets...]");
  int fd = open(argv[1], O_RDONLY);
  struct stat st {};
  check(fd >= 0 && fstat(fd, &st) == 0 && st.st_size > 0 && st.st_size < 0x3000000-Base, "bad image");
  check(mmap(reinterpret_cast<void*>(Base), st.st_size, PROT_READ,
             MAP_PRIVATE | MAP_FIXED_NOREPLACE, fd, 0) == reinterpret_cast<void*>(Base), "cannot map CE");
  close(fd);
  LogMan::Throw::InstallHandler([](const char* msg) { check(false, msg); });
  Config::Initialize();
  Config::Load();
  Threads::Thread::SetInternalPointers({
    [](Threads::ThreadFunc fn, void* arg, Threads::Flags, const char*) -> fextl::unique_ptr<Threads::Thread> {
      return fextl::make_unique<Worker>(fn, arg);
    }, []() {}
  });
  using namespace Config;
  check(strlen(argv[3]) == 3 && argv[3][1] == ':' &&
        strchr("01", argv[3][0]) && strchr("01", argv[3][2]), "expected afp:tso");
  Set(CONFIG_IS64BIT_MODE, "0");
  Set(CONFIG_TSOENABLED, argv[3][2] == '1' ? "1" : "0");
  Set(CONFIG_VECTORTSOENABLED, "0");
  Set(CONFIG_HALFBARRIERTSOENABLED, "0");
  Set(CONFIG_MEMCPYSETTSOENABLED, "0");
  Set(CONFIG_X87REDUCEDPRECISION, "1");
  Set(CONFIG_MULTIBLOCK, "1");
  Set(CONFIG_MAXINST, "5000");
  Set(CONFIG_DYNAMICL1CACHE, "1");
  Set(CONFIG_DISABLEL2CACHE, "0");
  Set(CONFIG_DISKCACHE, "1");
  Set(CONFIG_DISKCACHEPRUNESTALEENTRIES, "0");
  char tmp[] = "/tmp/fold8-XXXXXX";
  check(mkdtemp(tmp) != nullptr, "no cache directory");
  Set(CONFIG_DISKCACHEPATH, fextl::string(tmp) + "/");
  Set(CONFIG_DISABLETELEMETRY, "1");
  FEXCore::HostFeatures h {};
  h.ProcessFeatures.HostType = FEXCore::HostFeatures::HostTypeEnum::Wow64;
  h.DCacheLineLog2 = 4;
  h.SupportsAtomics = h.SupportsRCPC = h.SupportsTSOImm9 = true;
  h.SupportsFlagM = h.SupportsFlagM2 = h.SupportsFCMA = h.SupportsFRINTTS = true;
  h.SupportsAFP = argv[3][0] == '1';
  h.ErrataNEPFalseDependency = h.ErrataRNDRRSBroken = true;
  h.SupportsRPRES = h.SupportsI8MM = h.SupportsDotProd = true;
  h.SupportsPreserveAllABI = true;
  h.CPUMIDRs.push_back(0x510f0020);
  auto signals = FEX::DummyHandlers::CreateSignalDelegator();
  auto sys = FEX::DummyHandlers::CreateSyscallHandler();
  auto ctx = Context::Context::CreateNewContext(h);
  ctx->SetSignalDelegator(signals.get());
  ctx->SetSyscallHandler(sys.get());
  check(ctx->InitCore(), "InitCore failed");
  ctx->SetHardwareTSOSupport(false);
  auto thread = ctx->CreateThread();
  auto frame = thread->CurrentFrame;
  auto& cpu = frame->State;
  State::gdt_segment gdt[32] {};
  cpu.segment_arrays[0] = cpu.segment_arrays[1] = gdt;
  cpu.cs_idx = State::DEFAULT_USER_CS << 3;
  auto cs = State::GetSegmentFromIndex(cpu, cpu.cs_idx);
  State::SetGDTLimit(cs, 0xfffff);
  cs->D = 1;

  std::map<uint64_t, uintptr_t> targets;
  std::map<uintptr_t, size_t> blocks;
  for (int i = 4; i < argc; ++i) {
    uint64_t va = strtoull(argv[i], nullptr, 16);
    check(va >= Base && va < Base + st.st_size, "invalid guest address");
    // A second lookup populates L1 even for an existing multiblock entry.
    ctx->CompileRIP(thread, va);
    ctx->CompileRIP(thread, va);
    auto slot = cpu.L1Pointer + ((va << 4) & cpu.L1Mask);
    check(read_at<uint64_t>(slot + 8) == va, "L1 miss");
    auto host = read_at<uintptr_t>(slot);
    auto block = enclosing(host);
    targets[va] = host;
    blocks[block.start] = block.size;
  }
  // Ask the real FEX linker to patch direct jumps/calls between cached entries.
  using Link = uint64_t (*)(Core::CpuStateFrame*, Context::ExitFunctionLinkData*);
  auto link = reinterpret_cast<Link>(frame->Pointers.ExitFunctionLink);
  check(link != nullptr, "no linker");
  for (auto [base, size] : blocks) {
    auto tail = base + read_at<uint32_t>(base);
    for (auto p = base; p + 40 <= tail; p += 4) {
      if (read_at<uint32_t>(p) != 0x14000002 || read_at<uint32_t>(p + 4) != 0xd61f0000 ||
          read_at<uint32_t>(p + 12) != 0xd63f0000) continue;
      auto guest = read_at<uint64_t>(p + 24);
      if (!targets.count(guest)) continue;
      auto caller = p + read_at<int64_t>(p + 32);
      check(caller >= base + 8 && caller < p, "bad caller");
      auto record = reinterpret_cast<Context::ExitFunctionLinkData*>(p + 16);
      check(link(frame, record) == targets.at(guest), "bad link");
    }
  }
  auto out = fopen(argv[2], "wb");
  check(out != nullptr, "cannot create dump");
  static_assert(offsetof(State, L1Pointer) == 160);
  fprintf(out, "9e48af4 %c%c %zu %zu %zu %zu %zu %zu\n", argv[3][0], argv[3][2],
          targets.size(), blocks.size(), offsetof(State, FCW), offsetof(State, mxcsr),
          offsetof(State, flags) + X86State::X87FLAG_TOP_LOC, offsetof(State, mm));
  for (auto [va, entry] : targets) fprintf(out, "%lu %lu\n", va, entry);
  for (auto [addr, size] : blocks) {
    fprintf(out, "%lu %zu\n", addr, size);
    check(fwrite(reinterpret_cast<void*>(addr), 1, size, out) == size, "short write");
  }
  check(!fclose(out), "dump close failed");
  ctx->DestroyThread(thread);
  ctx.reset();
  std::filesystem::remove_all(tmp);
}
