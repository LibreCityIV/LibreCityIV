// Offscreen probe for the CE 35+35+35+111 color formats. Synthetic data only.
// Same-pixel input pattern from Khronos Vulkan-Samples, dynamic_rendering_local_read
// and subpasses. No attachment remapping: locations 0..3 stay inputs, 4 is output.
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gpu_shaders.h"
#ifdef HOST_ICD
#include <dlfcn.h>
#elif defined(VK_NO_PROTOTYPES)
#include "fragcoord_hal.h"
#endif

// Vulkan-Headers 1.3.275 shipped by NDK r28c predates the KHR declarations.
#ifndef VK_KHR_dynamic_rendering_local_read
struct VkPhysicalDeviceDynamicRenderingLocalReadFeaturesKHR {
    VkStructureType sType;
    void* pNext;
    VkBool32 dynamicRenderingLocalRead;
};
#define VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DYNAMIC_RENDERING_LOCAL_READ_FEATURES_KHR VkStructureType(1000232000)
#define VK_IMAGE_LAYOUT_RENDERING_LOCAL_READ_KHR VkImageLayout(1000232000)
#endif

#define CHECK(expr) do { VkResult result_ = (expr); if (result_ != VK_SUCCESS) { \
    fprintf(stderr, "%s -> VkResult %d\n", #expr, result_); exit(2); } } while (0)
#define REQUIRE(test) do { if (!(test)) { fprintf(stderr, "Failed: %s\n", #test); exit(2); } } while (0)

enum Mode : uint32_t { Split, Subpass, Dynamic };
constexpr const char* names[] = {"sampled", "subpass", "local"};
constexpr VkFormat rgb = VK_FORMAT_A2R10G10B10_UNORM_PACK32;
constexpr VkFormat formats[] = {rgb, rgb, rgb, VK_FORMAT_R16_SFLOAT, VK_FORMAT_R8G8B8A8_UNORM};
constexpr auto color = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
constexpr auto read = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
constexpr auto local = VK_IMAGE_LAYOUT_RENDERING_LOCAL_READ_KHR;
constexpr auto outputStage = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
constexpr auto inputStage = VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT;
constexpr auto writeAccess = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
constexpr auto readAccess = VK_ACCESS_INPUT_ATTACHMENT_READ_BIT;
constexpr auto coherent = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
constexpr VkImageSubresourceRange range{VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1};

int main(int argc, char** argv) {
    setvbuf(stdout, nullptr, _IOLBF, 0);
#ifdef HOST_ICD
    REQUIRE(argc >= 2);
    void* lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib) { fprintf(stderr, "%s\n", dlerror()); return 2; }
    struct { PFN_vkGetInstanceProcAddr get; } icd{
        reinterpret_cast<PFN_vkGetInstanceProcAddr>(dlsym(lib, "vkGetInstanceProcAddr"))};
    auto* hal = &icd;
    REQUIRE(hal->get);
    auto vkCreateInstance = reinterpret_cast<PFN_vkCreateInstance>(hal->get(nullptr, "vkCreateInstance"));
    REQUIRE(vkCreateInstance);
    ++argv;
    --argc;
#elif defined(VK_NO_PROTOTYPES)
    auto* hal = openTurnipDriver();
    REQUIRE(hal);
    auto vkCreateInstance = hal->create;
#endif
    bool smoke = false, keep = false, classic = false;
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--smoke")) smoke = true;
        else if (!strcmp(argv[i], "--keep")) keep = true;
        else if (!strcmp(argv[i], "--classic")) classic = true;
        else return 2;
    }
    const uint32_t w = smoke ? 127 : 2040, h = smoke ? 73 : 1540;
    VkRect2D rect{{0,0},{w,h}};
    const auto store = keep ? VK_ATTACHMENT_STORE_OP_STORE : VK_ATTACHMENT_STORE_OP_DONT_CARE;
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.apiVersion = VK_API_VERSION_1_3;
    VkInstanceCreateInfo ii{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ii.pApplicationInfo = &app;
    VkInstance inst;
    CHECK(vkCreateInstance(&ii, nullptr, &inst));
#ifdef VK_NO_PROTOTYPES
#include "instance.h"
    auto extensions = reinterpret_cast<PFN_vkEnumerateDeviceExtensionProperties>(
        hal->get(inst, "vkEnumerateDeviceExtensionProperties"));
    REQUIRE(extensions);
#else
    auto extensions = vkEnumerateDeviceExtensionProperties;
#endif
    uint32_t n = 1;
    VkPhysicalDevice gpu;
    VkResult er = vkEnumeratePhysicalDevices(inst, &n, &gpu);
    REQUIRE(n && (er == VK_SUCCESS || er == VK_INCOMPLETE));
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(gpu, &props);
    printf("gpu=%s driver=%08x extent=%ux%u keep=%u\n", props.deviceName, props.driverVersion, w,h,keep);
    REQUIRE(props.apiVersion >= VK_API_VERSION_1_1 && props.limits.maxColorAttachments >= 4);
    VkQueueFamilyProperties queues[32];
    n = 32;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &n, queues);
    uint32_t q = 0;
    while (q < n && !(queues[q].queueFlags & VK_QUEUE_GRAPHICS_BIT)) ++q;
    REQUIRE(q < n && queues[q].timestampValidBits > 0 && queues[q].timestampValidBits <= 64);
    const uint64_t mask = UINT64_MAX >> (64-queues[q].timestampValidBits);
    const char* ext = "VK_KHR_dynamic_rendering_local_read";
    CHECK(extensions(gpu, nullptr, &n, nullptr));
    auto* list = static_cast<VkExtensionProperties*>(calloc(n+1, sizeof(VkExtensionProperties)));
    REQUIRE(list);
    CHECK(extensions(gpu, nullptr, &n, list));
    bool advertised = false;
    for (uint32_t i = 0; i < n; ++i) advertised |= !strcmp(list[i].extensionName, ext);
    free(list);
    VkPhysicalDeviceDynamicRenderingLocalReadFeaturesKHR lr{
        VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DYNAMIC_RENDERING_LOCAL_READ_FEATURES_KHR};
    VkPhysicalDeviceDynamicRenderingFeatures dr{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DYNAMIC_RENDERING_FEATURES};
    VkPhysicalDeviceFeatures2 caps{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
    dr.pNext = &lr;
    if (advertised && props.apiVersion >= VK_API_VERSION_1_3) caps.pNext = &dr;
    vkGetPhysicalDeviceFeatures2(gpu, &caps);
    bool dynamic = !classic && dr.dynamicRendering && lr.dynamicRenderingLocalRead &&
                   caps.features.independentBlend && props.limits.maxColorAttachments >= 5;
    printf("KHR_local_read=%u dynamic=%u independentBlend=%u maxColorAttachments=%u period_ns=%.6f\n",
           lr.dynamicRenderingLocalRead, dynamic, caps.features.independentBlend,
           props.limits.maxColorAttachments, props.limits.timestampPeriod);
    float priority = 1;
    VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    qi.queueFamilyIndex = q;
    qi.queueCount = 1;
    qi.pQueuePriorities = &priority;
    VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO};
    di.queueCreateInfoCount = 1;
    di.pQueueCreateInfos = &qi;
    VkPhysicalDeviceFeatures enable{};
    if (dynamic) {
        enable.independentBlend = VK_TRUE;
        di.pEnabledFeatures = &enable;
        di.pNext = &dr;
        di.enabledExtensionCount = 1;
        di.ppEnabledExtensionNames = &ext;
    }
    VkDevice dev;
    CHECK(vkCreateDevice(gpu, &di, nullptr, &dev));
#ifdef VK_NO_PROTOTYPES
#include "device.h"
#endif
    auto begin = (PFN_vkCmdBeginRendering)vkGetDeviceProcAddr(dev, "vkCmdBeginRendering");
    auto end = (PFN_vkCmdEndRendering)vkGetDeviceProcAddr(dev, "vkCmdEndRendering");
    REQUIRE(!dynamic || (begin && end));
    const uint32_t modes = dynamic ? 3 : 2;
    VkQueue queue;
    vkGetDeviceQueue(dev, q, 0, &queue);
    VkPhysicalDeviceMemoryProperties mem;
    vkGetPhysicalDeviceMemoryProperties(gpu, &mem);
    auto alloc = [&](VkMemoryRequirements req, VkMemoryPropertyFlags flags) {
        VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        ai.allocationSize = req.size;
        for (uint32_t t = 0; t < mem.memoryTypeCount; ++t) {
            if (!(req.memoryTypeBits & (1u << t)) ||
                (mem.memoryTypes[t].propertyFlags & flags) != flags) continue;
            ai.memoryTypeIndex = t;
            VkDeviceMemory memory;
            CHECK(vkAllocateMemory(dev, &ai, nullptr, &memory));
            return memory;
        }
        fprintf(stderr, "No memory type with flags %x\n", flags);
        exit(2);
    };
    VkImage image[5];
    VkDeviceMemory imem[5];
    VkImageView view[5];
    VkMemoryRequirements req;
    for (uint32_t i = 0; i < 5; ++i) {
        VkImageCreateInfo im{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        im.imageType = VK_IMAGE_TYPE_2D;
        im.format = formats[i];
        im.extent = {w,h,1};
        im.mipLevels = im.arrayLayers = 1;
        im.samples = VK_SAMPLE_COUNT_1_BIT;
        im.usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | (i == 4 ? VK_IMAGE_USAGE_TRANSFER_SRC_BIT :
                   VK_IMAGE_USAGE_INPUT_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT);
        VkImageFormatProperties support;
        CHECK(vkGetPhysicalDeviceImageFormatProperties(gpu, im.format, im.imageType, im.tiling,
                                                      im.usage, 0, &support));
        CHECK(vkCreateImage(dev, &im, nullptr, &image[i]));
        vkGetImageMemoryRequirements(dev, image[i], &req);
        imem[i] = alloc(req, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        CHECK(vkBindImageMemory(dev, image[i], imem[i], 0));
        VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
        vi.image = image[i];
        vi.format = im.format;
        vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
        vi.subresourceRange = range;
        CHECK(vkCreateImageView(dev, &vi, nullptr, &view[i]));
    }
    VkBufferCreateInfo bi{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bi.size = 4*w*h;
    bi.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    VkBuffer buffer;
    CHECK(vkCreateBuffer(dev, &bi, nullptr, &buffer));
    vkGetBufferMemoryRequirements(dev, buffer, &req);
    auto bmem = alloc(req, coherent);
    CHECK(vkBindBufferMemory(dev, buffer, bmem, 0));
    void* data;
    CHECK(vkMapMemory(dev, bmem, 0, bi.size, 0, &data));
    VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
    VkSampler sampler;
    CHECK(vkCreateSampler(dev, &si, nullptr, &sampler));
    VkDescriptorPoolSize sizes[] = {{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,4},
                                    {VK_DESCRIPTOR_TYPE_INPUT_ATTACHMENT,8}};
    VkDescriptorPoolCreateInfo poolInfo{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    poolInfo.maxSets = modes;
    poolInfo.poolSizeCount = 2;
    poolInfo.pPoolSizes = sizes;
    VkDescriptorPool descriptors;
    CHECK(vkCreateDescriptorPool(dev, &poolInfo, nullptr, &descriptors));
    VkDescriptorSetLayout sets[3];
    VkDescriptorSet ds[3];
    VkPipelineLayout layout[3];
    for (uint32_t m = 0; m < modes; ++m) {
        VkDescriptorSetLayoutBinding bindings[4]{};
        VkDescriptorImageInfo infos[4]{};
        VkWriteDescriptorSet writes[4]{};
        auto type = sizes[m == Split ? 0 : 1].type;
        for (uint32_t i = 0; i < 4; ++i) {
            bindings[i] = {i,type,1,VK_SHADER_STAGE_FRAGMENT_BIT,nullptr};
            infos[i] = {m == Split ? sampler : VK_NULL_HANDLE,view[i],m == Dynamic ? local : read};
            writes[i].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
            writes[i].dstBinding = i;
            writes[i].descriptorCount = 1;
            writes[i].descriptorType = type;
            writes[i].pImageInfo = &infos[i];
        }
        VkDescriptorSetLayoutCreateInfo sl{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
        sl.bindingCount = 4;
        sl.pBindings = bindings;
        CHECK(vkCreateDescriptorSetLayout(dev, &sl, nullptr, &sets[m]));
        VkDescriptorSetAllocateInfo allocSet{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
        allocSet.descriptorPool = descriptors;
        allocSet.descriptorSetCount = 1;
        allocSet.pSetLayouts = &sets[m];
        CHECK(vkAllocateDescriptorSets(dev, &allocSet, &ds[m]));
        for (auto& write : writes) write.dstSet = ds[m];
        vkUpdateDescriptorSets(dev, 4, writes, 0, nullptr);
        VkPushConstantRange seedRange{VK_SHADER_STAGE_FRAGMENT_BIT,0,4};
        VkPipelineLayoutCreateInfo pl{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
        pl.setLayoutCount = pl.pushConstantRangeCount = 1;
        pl.pSetLayouts = &sets[m];
        pl.pPushConstantRanges = &seedRange;
        CHECK(vkCreatePipelineLayout(dev, &pl, nullptr, &layout[m]));
    }

    // Render passes 0 and 1 are independent. Pass 2 contains both subpasses.
    VkRenderPass passes[3];
    VkFramebuffer fbs[3];
    for (uint32_t pass = 0; pass < 3; ++pass) {
        VkAttachmentDescription desc[5]{};
        VkAttachmentReference inputs[4], outputs[4];
        for (uint32_t i = 0; i < 5; ++i) {
            desc[i].format = formats[i];
            desc[i].samples = VK_SAMPLE_COUNT_1_BIT;
            desc[i].loadOp = desc[i].stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
            desc[i].storeOp = pass == 2 && i < 4 ? store : VK_ATTACHMENT_STORE_OP_STORE;
            desc[i].stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
            desc[i].finalLayout = pass == 2 && i < 4 ? read : color;
            if (i < 4) {
                outputs[i] = {i,color};
                inputs[i] = {i,read};
            }
        }
        VkAttachmentReference result{pass == 2 ? 4u : 0u,color};
        VkSubpassDescription sub[2]{};
        sub[0].colorAttachmentCount = 4;
        sub[0].pColorAttachments = outputs;
        sub[1].colorAttachmentCount = 1;
        sub[1].pColorAttachments = &result;
        // A store at the end of the last subpass (including DONT_CARE)
        // also writes after the attachment's implicit layout transition.
        VkSubpassDependency dep{0,1,outputStage,inputStage|outputStage,
                                writeAccess,readAccess|writeAccess,VK_DEPENDENCY_BY_REGION_BIT};
        VkRenderPassCreateInfo rp{VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO};
        rp.attachmentCount = pass == 2 ? 5 : (pass == 0 ? 4 : 1);
        rp.pAttachments = pass == 1 ? desc+4 : desc;
        rp.subpassCount = pass == 2 ? 2 : 1;
        rp.pSubpasses = pass == 1 ? sub+1 : sub;
        if (pass == 2) {
            sub[1].inputAttachmentCount = 4;
            sub[1].pInputAttachments = inputs;
            rp.dependencyCount = 1;
            rp.pDependencies = &dep;
        }
        CHECK(vkCreateRenderPass(dev, &rp, nullptr, &passes[pass]));
        VkFramebufferCreateInfo fb{VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO};
        fb.renderPass = passes[pass];
        fb.attachmentCount = rp.attachmentCount;
        fb.pAttachments = pass == 1 ? view+4 : view;
        fb.width = w;
        fb.height = h;
        fb.layers = 1;
        CHECK(vkCreateFramebuffer(dev, &fb, nullptr, &fbs[pass]));
    }

    auto module = [&](const auto& code) {
        VkShaderModuleCreateInfo info{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        info.codeSize = sizeof(code);
        info.pCode = code;
        VkShaderModule shader;
        CHECK(vkCreateShaderModule(dev, &info, nullptr, &shader));
        return shader;
    };
    VkShaderModule vert = module(vs), producer = module(write4);
    VkShaderModule reader[3] = {module(sample4),module(input4),dynamic ? module(local4) : VK_NULL_HANDLE};
    VkViewport viewport{0,0,float(w),float(h),0,1};
    VkPipelineViewportStateCreateInfo vp{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    vp.viewportCount = vp.scissorCount = 1;
    vp.pViewports = &viewport;
    vp.pScissors = &rect;
    VkPipelineVertexInputStateCreateInfo vin{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo ia{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    ia.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkPipelineRasterizationStateCreateInfo rs{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    rs.lineWidth = 1;
    VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    ms.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
    VkPipelineRenderingCreateInfo pr{VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO};
    pr.colorAttachmentCount = 5;
    pr.pColorAttachmentFormats = formats;
    VkPipeline pipe[3][2];
    for (uint32_t m = 0; m < modes; ++m) for (uint32_t step = 0; step < 2; ++step) {
        VkPipelineShaderStageCreateInfo stages[] = {
            {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,nullptr,0,VK_SHADER_STAGE_VERTEX_BIT,vert,"main"},
            {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,nullptr,0,VK_SHADER_STAGE_FRAGMENT_BIT,
             step ? reader[m] : producer,"main"}
        };
        VkPipelineColorBlendAttachmentState blend[5]{};
        VkPipelineColorBlendStateCreateInfo cb{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
        cb.attachmentCount = m == Dynamic ? 5 : (step ? 1 : 4);
        cb.pAttachments = blend;
        for (uint32_t i = 0; i < cb.attachmentCount; ++i)
            blend[i].colorWriteMask = m != Dynamic || (i == 4) == bool(step) ? 15 : 0;
        VkGraphicsPipelineCreateInfo gp{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO};
        if (m == Dynamic) gp.pNext = &pr;
        else {
            gp.renderPass = passes[m == Subpass ? 2 : step];
            gp.subpass = m == Subpass ? step : 0;
        }
        gp.layout = layout[m];
        gp.pVertexInputState = &vin;
        gp.pInputAssemblyState = &ia;
        gp.pRasterizationState = &rs;
        gp.pViewportState = &vp;
        gp.pMultisampleState = &ms;
        gp.pColorBlendState = &cb;
        gp.stageCount = 2;
        gp.pStages = stages;
        CHECK(vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1, &gp, nullptr, &pipe[m][step]));
    }

    VkQueryPoolCreateInfo queryInfo{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
    queryInfo.queryType = VK_QUERY_TYPE_TIMESTAMP;
    queryInfo.queryCount = 2;
    VkQueryPool timer;
    CHECK(vkCreateQueryPool(dev, &queryInfo, nullptr, &timer));
    VkCommandPoolCreateInfo pi{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    pi.queueFamilyIndex = q;
    VkCommandPool pool;
    CHECK(vkCreateCommandPool(dev, &pi, nullptr, &pool));
    VkCommandBufferAllocateInfo ci{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    ci.commandPool = pool;
    ci.commandBufferCount = 1;
    VkCommandBuffer cmd;
    CHECK(vkAllocateCommandBuffers(dev, &ci, &cmd));

    auto startPass = [&](uint32_t index) {
        VkRenderPassBeginInfo info{VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO};
        info.renderPass = passes[index];
        info.framebuffer = fbs[index];
        info.renderArea = rect;
        vkCmdBeginRenderPass(cmd, &info, VK_SUBPASS_CONTENTS_INLINE);
    };
    auto barrier = [&](uint32_t i, VkImageLayout prev, VkImageLayout next,
                       VkAccessFlags src, VkAccessFlags dst) {
        VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        b.srcAccessMask = src;
        b.dstAccessMask = dst;
        b.oldLayout = prev;
        b.newLayout = next;
        b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        b.image = image[i];
        b.subresourceRange = range;
        return b;
    };
    auto run = [&](uint32_t m, uint32_t seed, bool verify) {
        CHECK(vkResetCommandPool(dev,pool,0));
        VkCommandBufferBeginInfo info{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        CHECK(vkBeginCommandBuffer(cmd,&info));
        vkCmdResetQueryPool(cmd,timer,0,2);
        vkCmdWriteTimestamp(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,timer,0);
        if (m == Dynamic) {
            VkRenderingAttachmentInfo attachments[5]{};
            VkImageMemoryBarrier bars[5];
            for (uint32_t i = 0; i < 5; ++i) {
                auto& a = attachments[i];
                a.sType = VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
                a.imageView = view[i];
                a.imageLayout = i == 4 ? color : local;
                a.loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
                a.storeOp = i == 4 ? VK_ATTACHMENT_STORE_OP_STORE : store;
                bars[i] = barrier(i,VK_IMAGE_LAYOUT_UNDEFINED,a.imageLayout,0,
                                  i == 4 ? writeAccess : writeAccess|readAccess);
            }
            vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,outputStage|inputStage,
                                 0,0,nullptr,0,nullptr,5,bars);
            VkRenderingInfo rendering{VK_STRUCTURE_TYPE_RENDERING_INFO};
            rendering.renderArea = rect;
            rendering.layerCount = 1;
            rendering.colorAttachmentCount = 5;
            rendering.pColorAttachments = attachments;
            begin(cmd,&rendering);
        } else startPass(m == Split ? 0 : 2);
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipe[m][0]);
        vkCmdPushConstants(cmd,layout[m],VK_SHADER_STAGE_FRAGMENT_BIT,0,sizeof(seed),&seed);
        vkCmdDraw(cmd,3,1,0,0);
        if (m == Split) {
            vkCmdEndRenderPass(cmd);
            VkImageMemoryBarrier bars[4];
            for (uint32_t i = 0; i < 4; ++i)
                bars[i] = barrier(i,color,read,writeAccess,VK_ACCESS_SHADER_READ_BIT);
            vkCmdPipelineBarrier(cmd,outputStage,inputStage,0,0,nullptr,0,nullptr,4,bars);
            startPass(1);
        } else if (m == Subpass) vkCmdNextSubpass(cmd,VK_SUBPASS_CONTENTS_INLINE);
        else {
            VkMemoryBarrier b{VK_STRUCTURE_TYPE_MEMORY_BARRIER,nullptr,writeAccess,readAccess};
            vkCmdPipelineBarrier(cmd,outputStage,inputStage,VK_DEPENDENCY_BY_REGION_BIT,1,&b,0,nullptr,0,nullptr);
        }
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipe[m][1]);
        vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,layout[m],0,1,&ds[m],0,nullptr);
        vkCmdDraw(cmd,3,1,0,0);
        if (m == Dynamic) end(cmd);
        else vkCmdEndRenderPass(cmd);
        vkCmdWriteTimestamp(cmd,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,timer,1);
        if (verify) {
            VkImageMemoryBarrier b = barrier(4,color,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                                             writeAccess,VK_ACCESS_TRANSFER_READ_BIT);
            vkCmdPipelineBarrier(cmd,outputStage,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,nullptr,0,nullptr,1,&b);
            VkBufferImageCopy copy{};
            copy.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT,0,0,1};
            copy.imageExtent = {w,h,1};
            vkCmdCopyImageToBuffer(cmd,image[4],b.newLayout,buffer,1,&copy);
            VkMemoryBarrier host{VK_STRUCTURE_TYPE_MEMORY_BARRIER,nullptr,VK_ACCESS_TRANSFER_WRITE_BIT,
                                 VK_ACCESS_HOST_READ_BIT};
            vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,
                                 0,1,&host,0,nullptr,0,nullptr);
        }
        CHECK(vkEndCommandBuffer(cmd));
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount = 1;
        submit.pCommandBuffers = &cmd;
        CHECK(vkQueueSubmit(queue,1,&submit,VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        uint64_t ticks[2];
        CHECK(vkGetQueryPoolResults(dev,timer,0,2,sizeof(ticks),ticks,sizeof(ticks[0]),
                                    VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT));
        if (verify) {
            auto* p = static_cast<uint8_t*>(data);
            uint32_t diff = 0;
            for (uint32_t y = 0; y < h; ++y) for (uint32_t x = 0; x < w; ++x) {
                const uint32_t expected[] = {3*x+5*y+seed,13*x+11*y+7*seed,
                                             31*x+23*y+17*seed,43*x+41*y+29*seed};
                for (uint32_t j = 0; j < 4; ++j)
                    if (*p++ != (expected[j]&255)) ++diff;
            }
            printf("check %s seed=%u pixels=%u differing_bytes=%u\n",names[m],seed,w*h,diff);
            if (diff) exit(1);
        }
        return double((ticks[1]-ticks[0]) & mask) * props.limits.timestampPeriod / 1e6;
    };

    for (uint32_t m = 0; m < modes; ++m) run(m,13,true);
    // Rotate order, then reverse. No readback in the timed or warmup runs.
    const uint32_t rounds = smoke ? 1 : 4;
    for (uint32_t round = 0; round <= rounds; ++round) {
        for (uint32_t pos = 0; pos < modes*2; ++pos) {
            uint32_t m = ((pos < modes ? pos : modes*2-1-pos)+round)%modes;
            double ms = run(m,31*round+123,false);
            if (round) printf("timing %u %u %s %.6f\n",round,pos,names[m],ms);
        }
    }
    for (uint32_t m = 0; m < modes; ++m) run(m,97,true);
    vkDestroyCommandPool(dev,pool,nullptr);
    vkDestroyQueryPool(dev,timer,nullptr);
    vkDestroyDescriptorPool(dev,descriptors,nullptr);
    vkDestroySampler(dev,sampler,nullptr);
    for (uint32_t m = 0; m < modes; ++m) {
        for (auto pipeline : pipe[m]) vkDestroyPipeline(dev,pipeline,nullptr);
        vkDestroyPipelineLayout(dev,layout[m],nullptr);
        vkDestroyDescriptorSetLayout(dev,sets[m],nullptr);
        vkDestroyShaderModule(dev,reader[m],nullptr);
    }
    vkDestroyShaderModule(dev,producer,nullptr);
    vkDestroyShaderModule(dev,vert,nullptr);
    for (uint32_t i = 0; i < 3; ++i) {
        vkDestroyFramebuffer(dev,fbs[i],nullptr);
        vkDestroyRenderPass(dev,passes[i],nullptr);
    }
    for (uint32_t i = 0; i < 5; ++i) {
        vkDestroyImageView(dev,view[i],nullptr);
        vkDestroyImage(dev,image[i],nullptr);
        vkFreeMemory(dev,imem[i],nullptr);
    }
    vkUnmapMemory(dev,bmem);
    vkDestroyBuffer(dev,buffer,nullptr);
    vkFreeMemory(dev,bmem,nullptr);
    vkDestroyDevice(dev,nullptr);
    vkDestroyInstance(inst,nullptr);
#ifdef VK_NO_PROTOTYPES
#ifndef HOST_ICD
    if (hal->common.close) hal->common.close(&hal->common);
#endif
#endif
    puts("PASS");
}
