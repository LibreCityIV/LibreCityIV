/* Host-only unit test with synthetic GPU responses. */
#define MAP_CAPS_EMBED 1
#include "map-caps.c"
#include <assert.h>

static int mask;
static VkResult VKAPI_CALL enumerate_ext(VkPhysicalDevice gpu, const char* layer,
                                         uint32_t *count, VkExtensionProperties *props) {
    (void)gpu;
    assert(!layer);
    const char* names[] = {"VK_EXT_map_memory_placed","VK_KHR_map_memory2","VK_EXT_external_memory_host"};
    unsigned n = 0;
    for (unsigned i = 0; i < 3; ++i) if (mask & (1 << i)) {
        if (props) {
            assert(n < *count);
            strcpy(props[n].extensionName,names[i]);
        }
        ++n;
    }
    *count = n;
    return VK_SUCCESS;
}
static void VKAPI_CALL props2(VkPhysicalDevice gpu, VkPhysicalDeviceProperties2 *props) {
    (void)gpu;
    assert(props->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2);
    props->properties.apiVersion=VK_API_VERSION_1_3;
    strcpy(props->properties.deviceName,"MOCK");
    void* next = props->pNext;
    if (mask&1) {
        VkPhysicalDeviceMapMemoryPlacedPropertiesEXT *p = next;
        assert(p && p->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAP_MEMORY_PLACED_PROPERTIES_EXT);
        p->minPlacedMemoryMapAlignment=16384;
        next=p->pNext;
    }
    if (mask&4) {
        VkPhysicalDeviceExternalMemoryHostPropertiesEXT *p = next;
        assert(p && p->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_MEMORY_HOST_PROPERTIES_EXT);
        p->minImportedHostPointerAlignment=4096;
        next=p->pNext;
    }
    assert(!next);
}
static void VKAPI_CALL features2(VkPhysicalDevice gpu, VkPhysicalDeviceFeatures2 *features) {
    (void)gpu;
    assert(features->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2);
    if (mask&1) {
        VkPhysicalDeviceMapMemoryPlacedFeaturesEXT *f = features->pNext;
        assert(f && f->sType==VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAP_MEMORY_PLACED_FEATURES_EXT && !f->pNext);
        f->memoryMapPlaced=f->memoryUnmapReserve=VK_TRUE;
    } else assert(!features->pNext);
}
static void VKAPI_CALL memory(VkPhysicalDevice gpu, VkPhysicalDeviceMemoryProperties *m) {
    (void)gpu;
    *m = (VkPhysicalDeviceMemoryProperties){.memoryTypeCount=2, .memoryTypes={{1,0},{6,0}}};
}
static PFN_vkVoidFunction VKAPI_CALL get_addr(VkInstance instance, const char *name) {
    (void)instance;
    if (!strcmp(name, "vkEnumerateDeviceExtensionProperties")) return (PFN_vkVoidFunction)enumerate_ext;
    if (!strcmp(name, "vkGetPhysicalDeviceProperties2")) return (PFN_vkVoidFunction)props2;
    if (!strcmp(name, "vkGetPhysicalDeviceFeatures2")) return (PFN_vkVoidFunction)features2;
    if (!strcmp(name, "vkGetPhysicalDeviceMemoryProperties")) return (PFN_vkVoidFunction)memory;
    return NULL;
}
int main(void) {
    for (mask=0;mask<8;++mask)
        assert(map_caps_device(get_addr, VK_NULL_HANDLE, VK_NULL_HANDLE)==0);
    puts("PASS 8 synthetic extension lists, checked pNext for each.");
}
