/*
 * Read-only query for DXVK's Vulkan path. Standalone: ./map-caps [loader]
 * Inside an ARM64 smoke test, build with -DMAP_CAPS_EMBED and call
 * map_caps_device() with its live loader, instance (1.1+) and selected GPU.
 */
#define _GNU_SOURCE
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <dlfcn.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void print_source(const char *label, PFN_vkVoidFunction f) {
    Dl_info info;
    if (dladdr((void *)f, &info) && info.dli_fname)
        printf("%s=%s\n", label, info.dli_fname);
}

#define PROC(type, name) PFN_##type name = (PFN_##type)gpa(instance, #type); \
    if (!name) { fprintf(stderr, "%s unavailable\n", #type); return 1; }

int map_caps_device(PFN_vkGetInstanceProcAddr gpa, VkInstance instance, VkPhysicalDevice gpu) {
    PROC(vkEnumerateDeviceExtensionProperties, enumerate_ext);
    PROC(vkGetPhysicalDeviceProperties2, get_props);
    PROC(vkGetPhysicalDeviceFeatures2, get_features);
    PROC(vkGetPhysicalDeviceMemoryProperties, get_memory);
    print_source("getProps2", (PFN_vkVoidFunction)get_props);
    uint32_t n = 0;
    if (enumerate_ext(gpu, NULL, &n, NULL) != VK_SUCCESS) return 1;
    VkExtensionProperties *ext = calloc(n ? n : 1, sizeof(*ext));
    if (!ext) return 1;
    VkResult r = enumerate_ext(gpu, NULL, &n, ext);
    if (r != VK_SUCCESS) { free(ext); return 1; }
    int placed = 0, map2 = 0, host = 0;
    for (uint32_t i = 0; i < n; ++i) {
        const char *s = ext[i].extensionName;
        placed |= !strcmp(s, "VK_EXT_map_memory_placed");
        map2 |= !strcmp(s, "VK_KHR_map_memory2");
        host |= !strcmp(s, "VK_EXT_external_memory_host");
    }
    free(ext);
    VkPhysicalDeviceMapMemoryPlacedFeaturesEXT f = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAP_MEMORY_PLACED_FEATURES_EXT };
    VkPhysicalDeviceMapMemoryPlacedPropertiesEXT p = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAP_MEMORY_PLACED_PROPERTIES_EXT };
    VkPhysicalDeviceExternalMemoryHostPropertiesEXT h = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_MEMORY_HOST_PROPERTIES_EXT };
    VkPhysicalDeviceProperties2 props = { .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2 };
    VkPhysicalDeviceFeatures2 features = { .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2 };
    if (host) props.pNext = &h;
    if (placed) { p.pNext = props.pNext; props.pNext = &p; features.pNext = &f; }
    get_props(gpu, &props);
    get_features(gpu, &features);
    uint32_t v = props.properties.apiVersion;
    printf("gpu=%s api=%u.%u.%u vendor=%#x device=%#x driver=%#x\n",
        props.properties.deviceName, VK_API_VERSION_MAJOR(v), VK_API_VERSION_MINOR(v),
        VK_API_VERSION_PATCH(v), props.properties.vendorID, props.properties.deviceID,
        props.properties.driverVersion);
    printf("EXT_map_memory_placed=%d KHR_map_memory2=%d EXT_external_memory_host=%d\n",
        placed, map2, host);
    if (placed) printf("memoryMapPlaced=%u memoryMapRangePlaced=%u memoryUnmapReserve=%u "
        "minPlacedMemoryMapAlignment=%" PRIu64 "\n",
        f.memoryMapPlaced, f.memoryMapRangePlaced, f.memoryUnmapReserve,
        (uint64_t)p.minPlacedMemoryMapAlignment);
    if (host) printf("minImportedHostPointerAlignment=%" PRIu64 "\n",
        (uint64_t)h.minImportedHostPointerAlignment);
    VkPhysicalDeviceMemoryProperties m;
    get_memory(gpu, &m);
    for (uint32_t i = 0; i < m.memoryTypeCount; ++i)
        if (m.memoryTypes[i].propertyFlags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)
            printf("hostVisibleType=%u heap=%u flags=%#x\n", i,
                m.memoryTypes[i].heapIndex, m.memoryTypes[i].propertyFlags);
    return 0;
}
#ifndef MAP_CAPS_EMBED
static int inspect(PFN_vkGetInstanceProcAddr gpa, VkInstance instance) {
    PROC(vkEnumeratePhysicalDevices, enumerate);
    uint32_t n = 0;
    if (enumerate(instance, &n, NULL) != VK_SUCCESS || !n) return 1;
    VkPhysicalDevice *dev = calloc(n, sizeof(*dev));
    if (!dev) return 1;
    int status = enumerate(instance, &n, dev) != VK_SUCCESS;
    if (!status)
        for (uint32_t i = 0; i < n; ++i)
            status |= map_caps_device(gpa, instance, dev[i]);
    free(dev);
    return status;
}
int main(int argc, char **argv) {
    void *lib = dlopen(argc > 1 ? argv[1] : "libvulkan.so", RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 1; }
    PFN_vkGetInstanceProcAddr gpa = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vkGetInstanceProcAddr");
    if (!gpa) { fprintf(stderr, "missing vkGetInstanceProcAddr\n"); return 1; }
    print_source("gpa", (PFN_vkVoidFunction)gpa);
    VkInstance instance = VK_NULL_HANDLE;
    PROC(vkEnumerateInstanceVersion, version);
    PROC(vkCreateInstance, create);
    uint32_t v = 0;
    if (version(&v) != VK_SUCCESS || v < VK_API_VERSION_1_1) {
        fprintf(stderr, "Vulkan 1.1 required\n"); return 1;
    }
    const VkApplicationInfo app = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "map-caps",
        .apiVersion = v < VK_API_VERSION_1_4 ? v : VK_API_VERSION_1_4 };
    printf("instanceAPI=%u.%u\n", VK_API_VERSION_MAJOR(app.apiVersion), VK_API_VERSION_MINOR(app.apiVersion));
    const VkInstanceCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &app };
    VkResult r = create(&ci, NULL, &instance);
    if (r != VK_SUCCESS) { fprintf(stderr, "vkCreateInstance: %d\n", r); return 1; }
    PROC(vkDestroyInstance, destroy);
    int status = inspect(gpa, instance);
    destroy(instance, NULL);
    dlclose(lib);
    if (status) fprintf(stderr, "GPU enumeration or query failed\n");
    return status;
}
#endif
