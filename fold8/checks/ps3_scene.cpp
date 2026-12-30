// Standalone PS1232 comparison. No game, frame capture or app state.
// The two fragment modules differ by one OpDemote replaced by OpNop.
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scene_shaders.h"
#if defined(FOLD_SCENE_JNI) || defined(HOST_ICD)
#include <dlfcn.h>
#else
#include "fragcoord_hal.h"
#endif

#ifdef FOLD_SCENE_JNI
#include <android/log.h>
#include <jni.h>
#include <stdarg.h>
struct SceneFailure {};
[[noreturn]] static void failScene() { throw SceneFailure{}; }

__attribute__((format(printf,2,3)))
static int sceneLog(FILE *stream,const char *format,...) {
    char line[768];
    va_list args;
    va_start(args,format);
    int n=vsnprintf(line,sizeof(line),format,args);
    va_end(args);
    if (n<0 || size_t(n)>=sizeof(line)) failScene();
    line[strcspn(line,"\r\n")]=0;
    int written=__android_log_write(stream==stderr?ANDROID_LOG_ERROR:ANDROID_LOG_INFO,"FoldScene",line);
    if (written<=0) failScene();
    return written;
}
#else
[[noreturn]] static void failScene() { exit(2); }
static constexpr auto sceneLog=fprintf;
#endif

#define REQUIRE(expr) do { if (!(expr)) { sceneLog(stderr,"failed at %d: %s\n",__LINE__,#expr); failScene(); } } while (0)
#define CHECK(expr) do { VkResult r_=(expr); if (r_!=VK_SUCCESS) { \
    sceneLog(stderr,"Vulkan %d at %d: %s\n",int(r_),__LINE__,#expr); failScene(); } } while (0)

using U=uint32_t;
struct Image { VkImage handle; VkDeviceMemory memory; VkImageView view; };
constexpr VkFormat rgb=VK_FORMAT_A2R10G10B10_UNORM_PACK32;
constexpr VkFormat formats[]={rgb,rgb,rgb,VK_FORMAT_R16_SFLOAT};
constexpr VkImageAspectFlags color=VK_IMAGE_ASPECT_COLOR_BIT;
constexpr VkImageAspectFlags zs=VK_IMAGE_ASPECT_DEPTH_BIT|VK_IMAGE_ASPECT_STENCIL_BIT;
constexpr auto colorLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
constexpr auto depthLayout=VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
constexpr U reference[]={1,8,0};
constexpr U bytes[]={4,4,4,2,4,1};

// A 20x22 pixel cell contains two triangles. The four index lists share
// the same 7,140 front cells. Except for the bare baseline, add a hidden
// layer on every second cell. Only index order changes between the three
// overlap cases. Draw boundaries, shader inputs and all six outputs agree.
namespace grid {
constexpr U cols=102, rows=70, cells=cols*rows, behind=cells/2;
constexpr U group[]={0,cells,20,2};
constexpr U pitch=6*(cells+behind);
constexpr U start=2048; // beyond all five mip uploads
constexpr U capacity=start+4*pitch*sizeof(uint16_t);
static_assert(3+8*cells<=65536 && cells%20==0);

static void fill(uint16_t *out,U span) {
    U n=0;
    auto quad=[&](U cell){
        constexpr U corner[]={0,1,2,2,1,3};
        for (U v:corner) out[n++]=uint16_t(3+4*cell+v);
    };
    U step=span?span:cells;
    for (U base=0;base<cells;base+=step) {
        for (U i=0;i<step;i++) quad(base+i);
        for (U i=0;i<span;i+=2) quad(cells+base+i);
    }
    REQUIRE(n==(span?pitch:6*cells));
}
}

static int hasKill(const char *text, bool assembly) {
    constexpr char word[]="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_0123456789";
    while (*text) {
        text+=strcspn(text,word);
        size_t n=strspn(text,word);
        auto is=[&](const char *op) { return n==strlen(op) && !memcmp(text,op,n); };
        if (is("kill") || (!assembly && (is("demote") || is("demote_if") || is("discard") ||
            is("discard_if") || is("terminate") || is("terminate_if")))) return 1;
        text+=n;
    }
    return 0;
}

static int runScene(bool smoke,const char *driverPath) {
#if defined(FOLD_SCENE_JNI) || defined(HOST_ICD)
#ifdef FOLD_SCENE_JNI
    // Lab3 initializes its bundled driver first. Borrow that dispatch for the
    // process lifetime, without opening a new driver or a system Vulkan loader.
    constexpr U host=0;
    void *bridge=dlopen(driverPath,RTLD_NOLOAD|RTLD_NOW|RTLD_LOCAL);
    REQUIRE(bridge);
    auto usingTurnip=reinterpret_cast<int(*)()>(dlsym(bridge,"gta4_android_is_using_turnip"));
    auto getProc=reinterpret_cast<void*(*)()>(dlsym(bridge,"gta4_android_get_vk_instance_proc_addr"));
    REQUIRE(usingTurnip && usingTurnip()==1);
    REQUIRE(getProc);
    auto get=reinterpret_cast<PFN_vkGetInstanceProcAddr>(getProc());
#else
    constexpr U host=1;
    void *lib=dlopen(driverPath,RTLD_NOW|RTLD_LOCAL);
    REQUIRE(lib);
    auto get=reinterpret_cast<PFN_vkGetInstanceProcAddr>(dlsym(lib,"vkGetInstanceProcAddr"));
#endif
    struct { PFN_vkGetInstanceProcAddr get; } icd{get};
    auto *hal=&icd;
    REQUIRE(hal->get);
    auto vkCreateInstance=PFN_vkCreateInstance(hal->get(nullptr,"vkCreateInstance"));
    REQUIRE(vkCreateInstance);
#else
    constexpr U host=0;
    auto *hal=openTurnipDriver(driverPath,sceneLog);
    REQUIRE(hal);
    auto vkCreateInstance=hal->create;
#endif
    const U w=smoke?127:2040,h=smoke?73:1540,n=w*h;
#ifdef FOLD_SCENE_MESH
    const bool mesh=!smoke;
#else
    constexpr bool mesh=false;
#endif
    VkApplicationInfo app{VK_STRUCTURE_TYPE_APPLICATION_INFO};
    app.apiVersion=VK_API_VERSION_1_3;
    VkInstanceCreateInfo ii{VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO};
    ii.pApplicationInfo=&app;
    VkInstance inst;
    CHECK(vkCreateInstance(&ii,nullptr,&inst));
#include "instance.h"
    U count=1;
    VkPhysicalDevice gpu;
    CHECK(vkEnumeratePhysicalDevices(inst,&count,&gpu));
    REQUIRE(count==1);
    VkPhysicalDeviceDriverProperties driver{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES};
    VkPhysicalDeviceProperties2 p2{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2,&driver};
    vkGetPhysicalDeviceProperties2(gpu,&p2);
    const auto &props=p2.properties;
    REQUIRE(props.apiVersion>=VK_API_VERSION_1_3 && props.limits.maxColorAttachments>=4);
    if (host) REQUIRE(props.deviceType==VK_PHYSICAL_DEVICE_TYPE_CPU);
    else REQUIRE(driver.driverID==VK_DRIVER_ID_MESA_TURNIP);
    VkPhysicalDevicePipelineExecutablePropertiesFeaturesKHR capture{
        VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PIPELINE_EXECUTABLE_PROPERTIES_FEATURES_KHR};
    VkPhysicalDeviceVulkan13Features cap13{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
    if (!host) cap13.pNext=&capture;
    VkPhysicalDeviceVulkan12Features cap12{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,&cap13};
    VkPhysicalDeviceFeatures2 caps{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2,&cap12};
    vkGetPhysicalDeviceFeatures2(gpu,&caps);
    REQUIRE(cap12.bufferDeviceAddress && cap12.vulkanMemoryModel &&
            cap13.shaderDemoteToHelperInvocation && cap13.dynamicRendering);
    REQUIRE(caps.features.textureCompressionBC && caps.features.samplerAnisotropy &&
            caps.features.occlusionQueryPrecise);
    bool stats=caps.features.pipelineStatisticsQuery;
    REQUIRE(host || (stats && capture.pipelineExecutableInfo));
    auto supported=[&](VkFormat f,VkFormatFeatureFlags flags){
        VkFormatProperties p{};
        vkGetPhysicalDeviceFormatProperties(gpu,f,&p);
        return (p.optimalTilingFeatures&flags)==flags;
    };
    constexpr auto zflags=VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT|VK_FORMAT_FEATURE_TRANSFER_SRC_BIT;
    bool d24=supported(VK_FORMAT_D24_UNORM_S8_UINT,zflags);
    auto depth=d24?VK_FORMAT_D24_UNORM_S8_UINT:VK_FORMAT_D32_SFLOAT_S8_UINT;
    REQUIRE(supported(depth,zflags));
    for (auto f:formats) REQUIRE(supported(f,VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT|VK_FORMAT_FEATURE_TRANSFER_SRC_BIT));
    constexpr auto bc=VK_FORMAT_BC1_RGBA_UNORM_BLOCK;
    REQUIRE(supported(bc,VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT|VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT|
                         VK_FORMAT_FEATURE_TRANSFER_DST_BIT));
    sceneLog(stdout,"scene width=%u height=%u depth=%u stats=%u host=%u\n",w,h,d24?24u:32u,U(stats),host);
    VkQueueFamilyProperties queues[32]{};
    count=32;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu,&count,queues);
    U family=0;
    while (family<count && !(queues[family].queueFlags&VK_QUEUE_GRAPHICS_BIT)) ++family;
    REQUIRE(family<count);
    float priority=1;
    VkDeviceQueueCreateInfo qi{VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO};
    qi.queueFamilyIndex=family; qi.queueCount=1; qi.pQueuePriorities=&priority;
    VkPhysicalDeviceVulkan13Features f13{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES};
    f13.shaderDemoteToHelperInvocation=f13.dynamicRendering=VK_TRUE;
    VkPhysicalDeviceVulkan12Features f12{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,&f13};
    f12.vulkanMemoryModel=f12.bufferDeviceAddress=VK_TRUE;
    VkPhysicalDeviceFeatures enable{};
    enable.pipelineStatisticsQuery=stats;
    enable.occlusionQueryPrecise=enable.textureCompressionBC=enable.samplerAnisotropy=VK_TRUE;
    VkDeviceCreateInfo di{VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,&f12};
    const char *exeExt=VK_KHR_PIPELINE_EXECUTABLE_PROPERTIES_EXTENSION_NAME;
    if (!host) {
        f13.pNext=&capture;
        di.enabledExtensionCount=1;
        di.ppEnabledExtensionNames=&exeExt;
    }
    di.pEnabledFeatures=&enable; di.queueCreateInfoCount=1; di.pQueueCreateInfos=&qi;
    VkDevice dev;
    CHECK(vkCreateDevice(gpu,&di,nullptr,&dev));
#include "device.h"
    VkQueue queue;
    vkGetDeviceQueue(dev,family,0,&queue);
    VkPhysicalDeviceMemoryProperties mem{};
    vkGetPhysicalDeviceMemoryProperties(gpu,&mem);
    auto allocate=[&](VkMemoryRequirements req,VkMemoryPropertyFlags flags) {
        VkMemoryAllocateInfo ai{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO};
        ai.allocationSize=req.size;
        for (U i=0;i<mem.memoryTypeCount;i++) {
            if (!(req.memoryTypeBits&(1u<<i)) || (mem.memoryTypes[i].propertyFlags&flags)!=flags) continue;
            ai.memoryTypeIndex=i;
            VkDeviceMemory result;
            CHECK(vkAllocateMemory(dev,&ai,nullptr,&result));
            return result;
        }
        sceneLog(stderr,"No compatible memory type\n");
        failScene();
    };
    auto image=[&](VkFormat format,U x,U y,U levels,VkImageAspectFlags aspect,VkImageUsageFlags use) {
        Image out{};
        VkImageCreateInfo ci{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
        ci.imageType=VK_IMAGE_TYPE_2D; ci.format=format; ci.extent={x,y,1};
        ci.mipLevels=levels; ci.arrayLayers=1; ci.samples=VK_SAMPLE_COUNT_1_BIT; ci.usage=use;
        CHECK(vkCreateImage(dev,&ci,nullptr,&out.handle));
        VkMemoryRequirements req;
        vkGetImageMemoryRequirements(dev,out.handle,&req);
        out.memory=allocate(req,VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        CHECK(vkBindImageMemory(dev,out.handle,out.memory,0));
        VkImageViewCreateInfo vi{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
        vi.image=out.handle; vi.viewType=VK_IMAGE_VIEW_TYPE_2D; vi.format=format;
        vi.subresourceRange={aspect,0,levels,0,1};
        CHECK(vkCreateImageView(dev,&vi,nullptr,&out.view));
        return out;
    };
    Image img[6]{};
    for (U i=0;i<4;i++) img[i]=image(formats[i],w,h,1,color,
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
    img[4]=image(depth,w,h,1,zs,VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
    img[5]=image(bc,16,16,5,color,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT);
    // One coherent allocation. The uniform block, indices and mip upload
    // are disjoint from all six readback planes, including the two aspects.
    U offset[6],total=mesh?(grid::capacity+255)&~255u:4096;
    for (U i=0;i<6;i++) { offset[i]=total; total=(total+n*bytes[i]+255)&~255u; }
    VkBufferCreateInfo bi{VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO};
    bi.size=total; bi.usage=VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT|VK_BUFFER_USAGE_INDEX_BUFFER_BIT|
                           VK_BUFFER_USAGE_TRANSFER_DST_BIT|VK_BUFFER_USAGE_TRANSFER_SRC_BIT;
    VkBuffer buffer;
    CHECK(vkCreateBuffer(dev,&bi,nullptr,&buffer));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(dev,buffer,&req);
    auto memory=allocate(req,VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    CHECK(vkBindBufferMemory(dev,buffer,memory,0));
    void *mapped;
    CHECK(vkMapMemory(dev,memory,0,VK_WHOLE_SIZE,0,&mapped));
    auto *data=static_cast<uint8_t*>(mapped);
    auto *baseline=static_cast<uint8_t*>(malloc(total));
    REQUIRE(baseline);
    float c[6][4]={{1,0,0,0},{8.f/255,0,0,0},{128,0,0,0},{1,0,0,0},{.25f,.5f,.25f,0},{1,0,0,0}};
    uint16_t indices[3]={0,1,2};
    memcpy(data,c,sizeof(c));
    memcpy(data+256,indices,sizeof(indices));
    if (mesh) {
        REQUIRE(w==20*grid::cols && h==22*grid::rows);
        for (U i=0;i<4;i++)
            grid::fill(reinterpret_cast<uint16_t*>(data+grid::start)+i*grid::pitch,grid::group[i]);
    }
    VkBufferImageCopy mips[5]{};
    for (U level=0;level<5;level++) {
        U size=16>>level,blocks=(size+3)/4;
        mips[level].bufferOffset=512+level*256;
        mips[level].imageSubresource={color,level,0,1};
        mips[level].imageExtent={size,size,1};
        for (U j=0;j<blocks*blocks;j++) {
            // BC1 endpoint 0 > endpoint 1. Every texel of every mip has alpha 1.
            U block[2]={0x39e79010u+((j+level)%4)*0x400u,0xe4b11b4eu};
            memcpy(data+mips[level].bufferOffset+8*j,block,8);
        }
    }
    VkSamplerCreateInfo si{VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO};
    si.minFilter=si.magFilter=VK_FILTER_LINEAR;
    si.mipmapMode=VK_SAMPLER_MIPMAP_MODE_LINEAR;
    si.addressModeU=si.addressModeV=si.addressModeW=VK_SAMPLER_ADDRESS_MODE_REPEAT;
    si.anisotropyEnable=VK_TRUE; si.maxAnisotropy=2; si.maxLod=4;
    VkSampler sampler;
    CHECK(vkCreateSampler(dev,&si,nullptr,&sampler));
    VkDescriptorSetLayoutBinding bindings[7]{};
    for (U i=0;i<7;i++) {
        auto type=i==6?VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER:
                  i%2?VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE:VK_DESCRIPTOR_TYPE_SAMPLER;
        bindings[i]={i,type,1,VK_SHADER_STAGE_FRAGMENT_BIT,nullptr};
    }
    VkDescriptorSetLayoutCreateInfo li{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    li.bindingCount=7; li.pBindings=bindings;
    VkDescriptorSetLayout sl;
    CHECK(vkCreateDescriptorSetLayout(dev,&li,nullptr,&sl));
    VkDescriptorPoolSize sizes[]={{VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,1},
        {VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE,3},{VK_DESCRIPTOR_TYPE_SAMPLER,3}};
    VkDescriptorPoolCreateInfo pi{VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO};
    pi.maxSets=1; pi.poolSizeCount=3; pi.pPoolSizes=sizes;
    VkDescriptorPool pool;
    CHECK(vkCreateDescriptorPool(dev,&pi,nullptr,&pool));
    VkDescriptorSetAllocateInfo ai{VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO};
    ai.descriptorPool=pool; ai.descriptorSetCount=1; ai.pSetLayouts=&sl;
    VkDescriptorSet set;
    CHECK(vkAllocateDescriptorSets(dev,&ai,&set));
    VkDescriptorImageInfo texture{sampler,img[5].view,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkDescriptorBufferInfo uniform{buffer,0,sizeof(c)};
    VkWriteDescriptorSet writes[7]{};
    for (U i=0;i<7;i++) {
        auto &wr=writes[i];
        wr.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        wr.dstSet=set; wr.dstBinding=i; wr.descriptorCount=1; wr.descriptorType=bindings[i].descriptorType;
        if (i<6) wr.pImageInfo=&texture; else wr.pBufferInfo=&uniform;
    }
    vkUpdateDescriptorSets(dev,7,writes,0,nullptr);
    VkPushConstantRange range{VK_SHADER_STAGE_VERTEX_BIT,0,8};
    VkPipelineLayoutCreateInfo layoutInfo{VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO};
    layoutInfo.setLayoutCount=1; layoutInfo.pSetLayouts=&sl;
    layoutInfo.pushConstantRangeCount=1; layoutInfo.pPushConstantRanges=&range;
    VkPipelineLayout layout;
    CHECK(vkCreatePipelineLayout(dev,&layoutInfo,nullptr,&layout));

    auto module=[&](const U *code,size_t size) {
        VkShaderModuleCreateInfo ci{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO};
        ci.codeSize=size; ci.pCode=code;
        VkShaderModule result;
        CHECK(vkCreateShaderModule(dev,&ci,nullptr,&result));
        return result;
    };
    VkPipelineShaderStageCreateInfo stages[2]{};
    for (U i=0;i<2;i++) {
        stages[i].sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
        stages[i].stage=i?VK_SHADER_STAGE_FRAGMENT_BIT:VK_SHADER_STAGE_VERTEX_BIT;
        stages[i].pName="main";
    }
    stages[0].module=module(vs,sizeof(vs));
    // Fixed DXVK common state, ALWAYS, 8 alpha bits, no point sprites.
    U specData[]={0x87u,0,0};
    VkSpecializationMapEntry entries[]={{0,0,4},{4,4,4},{5,8,4}};
    VkSpecializationInfo spec{3,entries,sizeof(specData),specData};
    stages[1].pSpecializationInfo=&spec;
    VkPipelineVertexInputStateCreateInfo vi{VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo ia{VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO};
    ia.topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkViewport viewport{0,0,float(w),float(h),0,1};
    VkPipelineViewportStateCreateInfo vp{VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO};
    vp.viewportCount=vp.scissorCount=1; vp.pViewports=&viewport;
    VkPipelineRasterizationStateCreateInfo rs{VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO};
    rs.lineWidth=1;
    VkPipelineMultisampleStateCreateInfo ms{VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO};
    ms.rasterizationSamples=VK_SAMPLE_COUNT_1_BIT;
    VkPipelineDepthStencilStateCreateInfo ds{VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO};
    ds.depthTestEnable=ds.depthWriteEnable=ds.stencilTestEnable=VK_TRUE;
    ds.depthCompareOp=VK_COMPARE_OP_LESS_OR_EQUAL;
    ds.front=ds.back={VK_STENCIL_OP_KEEP,VK_STENCIL_OP_REPLACE,VK_STENCIL_OP_KEEP,VK_COMPARE_OP_ALWAYS,255,255,0};
    VkPipelineColorBlendAttachmentState blends[4]{};
    for (auto &b:blends) b.colorWriteMask=15;
    VkPipelineColorBlendStateCreateInfo cb{VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO};
    cb.attachmentCount=4; cb.pAttachments=blends;
    VkDynamicState dyn[]={VK_DYNAMIC_STATE_SCISSOR,VK_DYNAMIC_STATE_STENCIL_REFERENCE};
    VkPipelineDynamicStateCreateInfo dy{VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO};
    dy.dynamicStateCount=2; dy.pDynamicStates=dyn;
    VkPipelineRenderingCreateInfo rt{VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO};
    rt.colorAttachmentCount=4; rt.pColorAttachmentFormats=formats;
    rt.depthAttachmentFormat=rt.stencilAttachmentFormat=depth;
    VkGraphicsPipelineCreateInfo gp{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,&rt};
    gp.stageCount=2; gp.pStages=stages; gp.layout=layout; gp.basePipelineIndex=-1;
    gp.pVertexInputState=&vi; gp.pInputAssemblyState=&ia; gp.pViewportState=&vp;
    gp.pRasterizationState=&rs; gp.pMultisampleState=&ms; gp.pDepthStencilState=&ds;
    gp.pColorBlendState=&cb; gp.pDynamicState=&dy;
    // This independent binding layout must reproduce the observed Turnip
    // decision on the two pipelines that are actually about to be drawn.
    auto verify=[&](VkPipeline pipe,U mask) {
        auto properties=PFN_vkGetPipelineExecutablePropertiesKHR(
            vkGetDeviceProcAddr(dev,"vkGetPipelineExecutablePropertiesKHR"));
        auto representations=PFN_vkGetPipelineExecutableInternalRepresentationsKHR(
            vkGetDeviceProcAddr(dev,"vkGetPipelineExecutableInternalRepresentationsKHR"));
        REQUIRE(properties && representations);
        VkPipelineInfoKHR info{VK_STRUCTURE_TYPE_PIPELINE_INFO_KHR,nullptr,pipe};
        VkPipelineExecutablePropertiesKHR exe[12]{};
        for (auto &e:exe) e.sType=VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_PROPERTIES_KHR;
        U count=12,frag=~0u;
        CHECK(properties(dev,&info,&count,exe));
        for (U j=0;j<count;j++) if (exe[j].stages&VK_SHADER_STAGE_FRAGMENT_BIT) {
            REQUIRE(frag==~0u && exe[j].stages==VK_SHADER_STAGE_FRAGMENT_BIT);
            frag=j;
        }
        REQUIRE(frag!=~0u);
        VkPipelineExecutableInfoKHR sub{VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_INFO_KHR,nullptr,pipe,frag};
        VkPipelineExecutableInternalRepresentationKHR reps[8]{};
        for (auto &r:reps) r.sType=VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_INTERNAL_REPRESENTATION_KHR;
        U size=8;
        CHECK(representations(dev,&sub,&size,reps));
        U expected=size;
        for (U j=0;j<size;j++) {
            REQUIRE(reps[j].isText && reps[j].dataSize>=16 && reps[j].dataSize<=1024*1024);
            reps[j].pData=calloc(1,reps[j].dataSize);
            REQUIRE(reps[j].pData);
        }
        CHECK(representations(dev,&sub,&size,reps));
        REQUIRE(expected==size);
        int nir=-1,ir3=-1,tag=-1;
        for (U j=0;j<size;j++) {
            auto &r=reps[j];
            char *text=static_cast<char*>(r.pData);
            REQUIRE(r.dataSize>=16 && memchr(text,0,r.dataSize) && strlen(text)>=16);
            if (!strcmp(r.name,"Final NIR")) {
                REQUIRE(nir<0);
                tag=strstr(text,"uses_discard")!=nullptr;
                nir=hasKill(text,false);
            } else if (!strcmp(r.name,"IR3 Assembly")) {
                REQUIRE(ir3<0);
                ir3=hasKill(text,true);
            }
            free(text);
        }
        sceneLog(stdout,"code mask=%u nir=%d ir3=%d tag=%d\n",mask,nir,ir3,tag);
        REQUIRE(ir3==int(!mask) && tag==ir3 && nir==ir3);
    };
    VkPipeline pipelines[2];
    for (U i=0;i<2;i++) {
        stages[1].module=i?module(opaque,sizeof(opaque)):module(original,sizeof(original));
        VkPipelineCacheCreateInfo empty{VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO};
        VkPipelineCache cache;
        CHECK(vkCreatePipelineCache(dev,&empty,nullptr,&cache));
        if (!host) gp.flags=VK_PIPELINE_CREATE_CAPTURE_INTERNAL_REPRESENTATIONS_BIT_KHR;
        CHECK(vkCreateGraphicsPipelines(dev,cache,1,&gp,nullptr,pipelines+i));
        if (!host) verify(pipelines[i],i);
        vkDestroyPipelineCache(dev,cache,nullptr);
        vkDestroyShaderModule(dev,stages[1].module,nullptr);
    }
    vkDestroyShaderModule(dev,stages[0].module,nullptr);
    VkCommandPoolCreateInfo pci{VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO};
    pci.flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    pci.queueFamilyIndex=family;
    VkCommandPool cp;
    CHECK(vkCreateCommandPool(dev,&pci,nullptr,&cp));
    VkCommandBufferAllocateInfo alloc{VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO};
    alloc.commandPool=cp; alloc.commandBufferCount=1;
    VkCommandBuffer cmd;
    CHECK(vkAllocateCommandBuffers(dev,&alloc,&cmd));
    VkQueryPool query[2]{};
    VkQueryPoolCreateInfo qp{VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO};
    qp.queryCount=1; qp.queryType=VK_QUERY_TYPE_OCCLUSION;
    CHECK(vkCreateQueryPool(dev,&qp,nullptr,query));
    if (stats) {
        qp.queryType=VK_QUERY_TYPE_PIPELINE_STATISTICS;
        qp.pipelineStatistics=VK_QUERY_PIPELINE_STATISTIC_FRAGMENT_SHADER_INVOCATIONS_BIT;
        CHECK(vkCreateQueryPool(dev,&qp,nullptr,query+1));
    }
    VkFence fence;
    VkFenceCreateInfo fi{VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    CHECK(vkCreateFence(dev,&fi,nullptr,&fence));
    auto begin=[&]() {
        CHECK(vkResetCommandBuffer(cmd,0));
        VkCommandBufferBeginInfo ci{VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
        ci.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        CHECK(vkBeginCommandBuffer(cmd,&ci));
    };
    auto finish=[&]() {
        CHECK(vkEndCommandBuffer(cmd));
        VkSubmitInfo submit{VK_STRUCTURE_TYPE_SUBMIT_INFO};
        submit.commandBufferCount=1; submit.pCommandBuffers=&cmd;
        CHECK(vkQueueSubmit(queue,1,&submit,fence));
        CHECK(vkWaitForFences(dev,1,&fence,VK_TRUE,10000000000ull));
        CHECK(vkResetFences(dev,1,&fence));
    };
    auto barrier=[&](U i,VkImageLayout from,VkImageLayout to,VkAccessFlags src,VkAccessFlags dst) {
        VkImageMemoryBarrier b{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
        b.srcAccessMask=src; b.dstAccessMask=dst;
        b.oldLayout=from; b.newLayout=to;
        b.srcQueueFamilyIndex=b.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED;
        b.image=img[i].handle; b.subresourceRange={i==4?zs:color,0,i==5?5u:1u,0,1};
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,VK_PIPELINE_STAGE_ALL_COMMANDS_BIT,
                             0,0,nullptr,0,nullptr,1,&b);
    };
    begin();
    barrier(5,VK_IMAGE_LAYOUT_UNDEFINED,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,0,VK_ACCESS_TRANSFER_WRITE_BIT);
    vkCmdCopyBufferToImage(cmd,buffer,img[5].handle,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,5,mips);
    barrier(5,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
            VK_ACCESS_TRANSFER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT);
    finish();

    VkRenderingAttachmentInfo targets[5]{};
    for (U i=0;i<5;i++) {
        auto &t=targets[i];
        t.sType=VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO;
        t.imageView=img[i].view; t.imageLayout=i==4?depthLayout:colorLayout;
        t.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR; t.storeOp=VK_ATTACHMENT_STORE_OP_STORE;
    }
    targets[3].clearValue.color.float32[0]=-1;
    targets[4].clearValue.depthStencil={1,90};
    VkRenderingInfo ri{VK_STRUCTURE_TYPE_RENDERING_INFO};
    ri.renderArea={{0,0},{w,h}}; ri.layerCount=1;
    ri.colorAttachmentCount=4; ri.pColorAttachments=targets;
    ri.pDepthAttachment=ri.pStencilAttachment=targets+4;
    constexpr auto write=VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT|VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
    constexpr auto access=write|VK_ACCESS_COLOR_ATTACHMENT_READ_BIT|VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT;
    enum Scene : U { Visible, Tie, Blocked, Split, Reverse, Fade };
    const char *names[]={"visible","tie","blocked","split",nullptr,"fade"};
    const char *gridNames[]={"bare","remote","nearby","paired","reverse","fade"};
    auto trial=[&](U scene,bool fs,U mask,bool save) {
        bool indexedGrid=mesh && scene!=Fade;
        begin();
        for (U i=0;i<5;i++) barrier(i,VK_IMAGE_LAYOUT_UNDEFINED,targets[i].imageLayout,0,access);
        vkCmdResetQueryPool(cmd,query[fs],0,1);
        vkCmdBeginRendering(cmd,&ri);
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipelines[mask]);
        vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,layout,0,1,&set,0,nullptr);
        vkCmdBindIndexBuffer(cmd,buffer,indexedGrid?grid::start:256,VK_INDEX_TYPE_UINT16);
        // Keep the visibility proof and the FS count in separate submissions.
        vkCmdBeginQuery(cmd,query[fs],0,fs?0:VK_QUERY_CONTROL_PRECISE_BIT);
        if (indexedGrid) {
            vkCmdSetScissor(cmd,0,1,&ri.renderArea);
            vkCmdSetStencilReference(cmd,VK_STENCIL_FACE_FRONT_AND_BACK,0);
            float layer[]={0,0};
            vkCmdPushConstants(cmd,layout,VK_SHADER_STAGE_VERTEX_BIT,0,sizeof(layer),layer);
            if (scene==Reverse) {
                // Replay the remote list back layer first. All 1.5 screens
                // must pass, yet the final image must still match bare A.
                vkCmdDrawIndexed(cmd,6*grid::behind,1,grid::pitch+6*grid::cells,0,0);
                vkCmdDrawIndexed(cmd,6*grid::cells,1,grid::pitch,0,0);
            } else {
                U count=grid::group[scene]?grid::pitch/grid::rows:6*grid::cols;
                for (U i=0;i<grid::rows;i++)
                    vkCmdDrawIndexed(cmd,count,1,scene*grid::pitch+i*count,0,0);
            }
        } else for (U i=0;i<3;i++) {
            U width=scene==Split && i<2?w*(2+i)/4:w;
            VkRect2D rect{{0,0},{width,h}};
            vkCmdSetScissor(cmd,0,1,&rect);
            vkCmdSetStencilReference(cmd,VK_STENCIL_FACE_FRONT_AND_BACK,reference[i]);
            float layer[]={scene==Tie?.5f:(scene==Visible?3-i:i+1)*.25f,i*.125f};
            vkCmdPushConstants(cmd,layout,VK_SHADER_STAGE_VERTEX_BIT,0,sizeof(layer),layer);
            vkCmdDrawIndexed(cmd,3,1,0,0,0);
        }
        vkCmdEndQuery(cmd,query[fs],0);
        vkCmdEndRendering(cmd);
        for (U i=0;i<5;i++) barrier(i,targets[i].imageLayout,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                                     write,VK_ACCESS_TRANSFER_READ_BIT);
        for (U i=0;i<6;i++) {
            auto aspect=i==4?VK_IMAGE_ASPECT_DEPTH_BIT:i==5?VK_IMAGE_ASPECT_STENCIL_BIT:VK_IMAGE_ASPECT_COLOR_BIT;
            VkBufferImageCopy copy{};
            copy.bufferOffset=offset[i];
            copy.imageSubresource={U(aspect),0,0,1}; copy.imageExtent={w,h,1};
            vkCmdCopyImageToBuffer(cmd,img[i==5?4:i].handle,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,buffer,1,&copy);
        }
        VkMemoryBarrier readback{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
        readback.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT; readback.dstAccessMask=VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&readback,0,nullptr,0,nullptr);
        finish();
        uint64_t value=0;
        CHECK(vkGetQueryPoolResults(dev,query[fs],0,1,sizeof(value),&value,sizeof(value),VK_QUERY_RESULT_64_BIT));
        const bool killed=scene==Fade && !mask;
        const bool negative=scene==Fade && mask;
        U expected=killed?0:n;
        if (scene==Reverse) expected+=n/2;
        if (!mesh && (scene==Visible || scene==Tie)) expected=3*n;
        U diff[6]{};
        // Check the winning layer independently of the pair. Ignore only the
        // undefined X8 of a D24 transfer. D32, half and color compare all bits.
        U badDepth=0,badStencil=0;
        for (U j=0;j<n;j++) {
            U x=j%w;
            U front=scene==Visible || scene==Tie ? 2 : scene==Split ? (x<w/2?0:x<3*w/4?1:2) : 0;
            U quarter=killed?4:scene==Tie?2:scene==Split?front+1:1;
            if (indexedGrid) quarter=1+((x/20+(j/w)/22)&1);
            badStencil+=data[offset[5]+j]!=(killed?90:indexedGrid?0:reference[front]);
            auto *z=data+offset[4]+4*j;
            if (d24) {
                z[3]=0;
                U raw;
                memcpy(&raw,z,4);
                U ideal=quarter*0xffffffu/4;
                badDepth+=raw<ideal || raw>ideal+1;
            } else {
                float actual;
                memcpy(&actual,z,4);
                badDepth+=actual!=quarter*.25f;
            }
        }
        for (U i=0;i<6;i++) {
            auto *a=baseline+offset[i],*b=data+offset[i];
            if (save) memcpy(a,b,n*bytes[i]);
            else if (memcmp(a,b,n*bytes[i])) {
                for (U j=0;j<n;j++) diff[i]+=memcmp(a+j*bytes[i],b+j*bytes[i],bytes[i])!=0;
            }
        }
        sceneLog(stdout,"trial scene=%s query=%s mask=%u value=%llu diffs=%u,%u,%u,%u,%u,%u\n",
               mesh?gridNames[scene]:names[scene],fs?"fs":"samples",mask,(unsigned long long)value,
               diff[0],diff[1],diff[2],diff[3],diff[4],diff[5]);
        REQUIRE(!badDepth && !badStencil);
        REQUIRE(fs?value>0:value==expected);
        for (U different:diff) REQUIRE(negative?different>0:different==0);
    };
    for (U scene=Visible;scene<=Fade;scene++) {
        if (scene==Reverse && !mesh) continue;
        if (scene==Fade) {
            // Deliberately break the opaque proof in this private scene.
            c[0][0]=0;
            memcpy(data,c,sizeof(c));
        }
        // Compare every grid order with the same bare A image.
        trial(scene,false,0,!mesh || scene==Visible || scene==Fade);
        trial(scene,false,0,false);
        trial(scene,false,1,false);
        if (stats && scene<Reverse) {
            const U order[]={0,1,1,0};
            for (U mask:order) trial(scene,true,mask,false);
        }
    }
    free(baseline);
    vkDestroyFence(dev,fence,nullptr);
    vkDestroyCommandPool(dev,cp,nullptr);
    for (auto handle:query) if (handle) vkDestroyQueryPool(dev,handle,nullptr);
    for (auto handle:pipelines) vkDestroyPipeline(dev,handle,nullptr);
    vkDestroyPipelineLayout(dev,layout,nullptr);
    vkDestroyDescriptorPool(dev,pool,nullptr);
    vkDestroyDescriptorSetLayout(dev,sl,nullptr);
    vkDestroySampler(dev,sampler,nullptr);
    vkUnmapMemory(dev,memory);
    vkDestroyBuffer(dev,buffer,nullptr);
    vkFreeMemory(dev,memory,nullptr);
    for (auto &item:img) {
        vkDestroyImageView(dev,item.view,nullptr);
        vkDestroyImage(dev,item.handle,nullptr);
        vkFreeMemory(dev,item.memory,nullptr);
    }
    vkDestroyDevice(dev,nullptr);
    vkDestroyInstance(inst,nullptr);
#if !defined(HOST_ICD) && !defined(FOLD_SCENE_JNI)
    hal->common.close(&hal->common);
#endif
    sceneLog(stdout,"PASS\n");
    return 0;
}

#ifdef FOLD_SCENE_JNI
// One private process per trial. On failure return to the guarded caller.
// Never exit the VM, retry with partial Vulkan state, or change cwd/stdio.
extern "C" JNIEXPORT jint JNICALL Java_com_gta4recomp_FoldScene_run(JNIEnv*,jobject,jboolean smoke) {
    static bool claimed=false;
    if (__atomic_exchange_n(&claimed,true,__ATOMIC_ACQ_REL)) return 2;
    try {
        return runScene(smoke==JNI_TRUE,"libgta4recomp.so");
    } catch (...) {
        return 2;
    }
}
#else
int main(int argc,char **argv) {
    setvbuf(stdout,nullptr,_IOLBF,0);
#ifdef HOST_ICD
    REQUIRE(argc>=2);
    const char *path=argv[1];
    ++argv;
    --argc;
#else
    const char *path="./libvulkan_freedreno.so";
#endif
    const bool smoke=argc==2 && !strcmp(argv[1],"--smoke");
    REQUIRE(smoke || argc==1);
    return runScene(smoke,path);
}
#endif
