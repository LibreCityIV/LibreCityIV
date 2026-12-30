#pragma once
#include <dlfcn.h>
#include <stddef.h>
// LP64 Android hardware.h / hwvulkan.h. Load only the standalone A8xx
// Android Vulkan HAL in the private probe directory. No fallback to system.
struct HardwareModule;
struct HardwareDevice;
struct HardwareMethods {
    int (*open)(const HardwareModule*, const char*, HardwareDevice**);
};
struct HardwareModule {
    uint32_t tag;
    uint16_t module_api_version, hal_api_version;
    const char *id, *name, *author;
    HardwareMethods* methods;
    void* dso;
    uint64_t reserved[25];
};
struct HardwareDevice {
    uint32_t tag, version;
    HardwareModule* module;
    uint64_t reserved[12];
    int (*close)(HardwareDevice*);
};
struct VulkanHal {
    HardwareDevice common;
    PFN_vkEnumerateInstanceExtensionProperties enumerate;
    PFN_vkCreateInstance create;
    PFN_vkGetInstanceProcAddr get;
};
static_assert(sizeof(HardwareModule)==248 && sizeof(VulkanHal)==144);
static_assert(offsetof(HardwareModule, methods)==32 && offsetof(VulkanHal, get)==136);
static VulkanHal* openTurnipDriver(const char *path="./libvulkan_freedreno.so",
                                   int (*log)(FILE*,const char*,...)=fprintf) {
    void* library = dlopen(path,RTLD_NOW | RTLD_LOCAL);
    if (!library) { log(stderr,"Turnip A8xx unavailable: %s\n",dlerror()); return nullptr; }
    auto* module = static_cast<HardwareModule*>(dlsym(library,"HMI"));
    if (!module || module->tag!=0x48574d54 || !module->id ||
        strcmp(module->id,"vulkan") || !module->methods || !module->methods->open) {
        log(stderr,"No compatible Vulkan HAL module\n");
        return nullptr;
    }
    HardwareDevice* base=nullptr;
    int status=module->methods->open(module,"vk0",&base);
    if (status || !base || base->tag!=0x48574454) {
        log(stderr,"Opening Vulkan HAL device failed (%d)\n",status);
        return nullptr;
    }
    auto* driver=reinterpret_cast<VulkanHal*>(base);
    if (!driver->create || !driver->get) {
        log(stderr,"Incomplete Vulkan HAL device\n");
        return nullptr;
    }
    log(stdout,"Turnip A8xx HAL: %s [%s]\n",module->name,module->author);
    if (log==fprintf) fflush(stdout);
    return driver;
}
