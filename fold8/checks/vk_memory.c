/* Standalone Android ARM64 diagnostic. No surfaces, submissions, or persistent files.
 * "$NDK_BIN/aarch64-linux-android29-clang" -std=c11 -O2 -Wall -Werror \
 *     fold8/checks/vk_memory.c -lvulkan -o "$WORK/vk-probe"
 */
#include <vulkan/vulkan.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BDA VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT
#define HC (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)
#define CHECK(call) do { VkResult r = (call); if (r != VK_SUCCESS) { \
    fprintf(stderr, "%s returned %d\n", #call, r); return 1; } } while (0)

static uint32_t host, uncached;

static int sample(VkDevice device, uint32_t usage, PFN_vkGetDeviceBufferMemoryRequirements get13) {
    VkBufferCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size = 65536, .usage = usage, .sharingMode = VK_SHARING_MODE_EXCLUSIVE };
    VkBuffer buffer;
    CHECK(vkCreateBuffer(device, &ci, NULL, &buffer));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(device, buffer, &req);
    VkMemoryDedicatedRequirements dedicated = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_REQUIREMENTS };
    VkMemoryRequirements2 req2 = { .sType = VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2,
        .pNext = &dedicated };
    VkBufferMemoryRequirementsInfo2 info = {
        .sType = VK_STRUCTURE_TYPE_BUFFER_MEMORY_REQUIREMENTS_INFO_2, .buffer = buffer };
    vkGetBufferMemoryRequirements2(device, &info, &req2);
    printf("usage=0x%05x size=%" PRIu64 " align=%" PRIu64 " bits=%#x bits2=%#x",
           usage, req.size, req.alignment, req.memoryTypeBits, req2.memoryRequirements.memoryTypeBits);
    if (get13) {
        VkDeviceBufferMemoryRequirements in = {
            .sType = VK_STRUCTURE_TYPE_DEVICE_BUFFER_MEMORY_REQUIREMENTS, .pCreateInfo = &ci };
        VkMemoryRequirements2 result = { .sType = VK_STRUCTURE_TYPE_MEMORY_REQUIREMENTS_2 };
        get13(device, &in, &result);
        printf(" bits13=%#x", result.memoryRequirements.memoryTypeBits);
    }
    vkDestroyBuffer(device, buffer, NULL);
    uint32_t candidates = req.memoryTypeBits & host;
    printf(" HC=%#x HC_uncached=%#x", candidates, req.memoryTypeBits & uncached);
    uint32_t mapped = 0;
    for (uint32_t i = 0; i < 32; ++i) {
        uint32_t bit = 1u << i;
        if (!(candidates & bit)) continue;
        CHECK(vkCreateBuffer(device, &ci, NULL, &buffer));
        VkMemoryDedicatedAllocateInfo one = { .sType = VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO,
            .buffer = buffer };
        VkMemoryAllocateFlagsInfo flags = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO,
            .flags = (usage & BDA) ? VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT : 0,
            .pNext = dedicated.requiresDedicatedAllocation ? &one : NULL };
        VkMemoryAllocateInfo alloc = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
            .allocationSize = req.size, .memoryTypeIndex = i, .pNext = &flags };
        VkDeviceMemory memory = VK_NULL_HANDLE;
        VkResult result = vkAllocateMemory(device, &alloc, NULL, &memory);
        if (!result) {
            result = vkBindBufferMemory(device, buffer, memory, 0);
            if (!result) {
                void *ptr = NULL;
                result = vkMapMemory(device, memory, 0, VK_WHOLE_SIZE, 0, &ptr);
                if (!result) {
                    memset(ptr, 0x5a, ci.size);
                    vkUnmapMemory(device, memory);
                    mapped |= bit;
                } else printf(" map[%u]=%d", i, result);
            } else printf(" bind[%u]=%d", i, result);
        } else printf(" alloc[%u]=%d", i, result);
        vkDestroyBuffer(device, buffer, NULL);
        if (memory) vkFreeMemory(device, memory, NULL);
    }
    printf(" mapped=%#x\n", mapped);
    return 0;
}

static int inspect(VkPhysicalDevice gpu) {
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(gpu, &props);
    printf("gpu=%s driver=%#x api=%u.%u.%u\n", props.deviceName, props.driverVersion,
           VK_VERSION_MAJOR(props.apiVersion), VK_VERSION_MINOR(props.apiVersion),
           VK_VERSION_PATCH(props.apiVersion));
    if (props.apiVersion < VK_API_VERSION_1_3) return 1;
    VkPhysicalDeviceMemoryProperties mem;
    vkGetPhysicalDeviceMemoryProperties(gpu, &mem);
    host = uncached = 0;
    for (uint32_t i = 0; i < mem.memoryTypeCount; ++i) {
        VkMemoryPropertyFlags f = mem.memoryTypes[i].propertyFlags;
        printf("type=%u bit=%#x heap=%u flags=%#x\n", i, 1u << i, mem.memoryTypes[i].heapIndex, f);
        if ((f & HC) == HC) {
            host |= 1u << i;
            if (!(f & VK_MEMORY_PROPERTY_HOST_CACHED_BIT)) uncached |= 1u << i;
        }
    }
    uint32_t n = 0;
    CHECK(vkEnumerateDeviceExtensionProperties(gpu, NULL, &n, NULL));
    VkExtensionProperties *extensions = calloc(n, sizeof(*extensions));
    if (!extensions) return 1;
    CHECK(vkEnumerateDeviceExtensionProperties(gpu, NULL, &n, extensions));
    const char *name = VK_EXT_TRANSFORM_FEEDBACK_EXTENSION_NAME;
    int xfb = 0;
    for (uint32_t i = 0; i < n; ++i) xfb |= !strcmp(extensions[i].extensionName, name);
    free(extensions);
    VkPhysicalDeviceTransformFeedbackFeaturesEXT tf = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_TRANSFORM_FEEDBACK_FEATURES_EXT };
    VkPhysicalDeviceMaintenance4Features m4 = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAINTENANCE_4_FEATURES, .pNext = xfb ? &tf : NULL };
    VkPhysicalDeviceBufferDeviceAddressFeatures bda = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES, .pNext = &m4 };
    VkPhysicalDeviceFeatures2 features = { .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,
        .pNext = &bda };
    vkGetPhysicalDeviceFeatures2(gpu, &features);
    xfb = xfb && tf.transformFeedback;
    tf.geometryStreams = VK_FALSE;
    bda.bufferDeviceAddressCaptureReplay = bda.bufferDeviceAddressMultiDevice = VK_FALSE;
    int supported = bda.bufferDeviceAddress;
    printf("HC=%#x HC_uncached=%#x BDA=%d transformFeedback=%d maintenance4=%u\n",
           host, uncached, supported, xfb, m4.maintenance4);

    uint32_t count = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, NULL);
    VkQueueFamilyProperties *queues = calloc(count, sizeof(*queues));
    if (!queues) return 1;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &count, queues);
    uint32_t q = 0;
    while (q < count && !(queues[q].queueFlags & VK_QUEUE_GRAPHICS_BIT)) ++q;
    free(queues);
    if (q == count) return 1;
    const float priority = 1;
    VkDeviceQueueCreateInfo queue = { .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = q, .queueCount = 1, .pQueuePriorities = &priority };
    int status = 0;
    for (int enabled = supported; enabled >= 0; --enabled) {
        bda.bufferDeviceAddress = enabled;
        m4.pNext = xfb ? &tf : NULL;
        VkDeviceCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
            .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue, .pNext = &bda,
            .enabledExtensionCount = xfb, .ppEnabledExtensionNames = &name };
        VkDevice device;
        CHECK(vkCreateDevice(gpu, &ci, NULL, &device));
        PFN_vkGetDeviceBufferMemoryRequirements get13 = m4.maintenance4 ?
            (PFN_vkGetDeviceBufferMemoryRequirements)vkGetDeviceProcAddr(device,
                "vkGetDeviceBufferMemoryRequirements") : NULL;
        printf("device BDA=%d\n", enabled);
        const uint32_t masks[] = {0xa0, 0xa2, 0x80, 0x40, 0x01, 0x02, 0x10,
            0x20, 0x03, 0x82, 0x42, 0x12, 0xc0, 0xd1, 0xf3, 0xff, 0x1ff, 0x19ff};
        for (size_t i = 0; i < sizeof(masks) / sizeof(*masks); ++i) {
            if ((masks[i] & 0x1800) && !xfb) continue;
            if (enabled) status |= sample(device, masks[i] | BDA, get13);
            status |= sample(device, masks[i], get13);
        }
        vkDestroyDevice(device, NULL);
    }
    return status;
}

int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    VkApplicationInfo app = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName = "Fold8 Memory Probe", .apiVersion = VK_API_VERSION_1_3 };
    VkInstanceCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &app };
    VkInstance instance;
    CHECK(vkCreateInstance(&ci, NULL, &instance));
    VkPhysicalDevice devices[8];
    uint32_t count = 8;
    CHECK(vkEnumeratePhysicalDevices(instance, &count, devices));
    int status = !count;
    for (uint32_t i = 0; i < count; ++i) status |= inspect(devices[i]);
    vkDestroyInstance(instance, NULL);
    return status;
}
