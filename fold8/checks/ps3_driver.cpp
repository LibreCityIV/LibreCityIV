// C++20 with the pinned Vulkan-Headers. No Vulkan library or game files.
// Each argument runs in a fresh process, like the opt-in Android loader.
#include <cassert>
#include <cstdio>
#include <vector>
#define __android_log_print(level,tag,...) (std::printf(__VA_ARGS__),std::puts(""))
#include "../../android/app/src/main/cpp/fold8_ps3_driver.h"

namespace f=fold_ps3;
using f::U;
using f::View;
static View mode;
static VkDevice dev=(VkDevice)1;
static VkCommandBuffer cmd=(VkCommandBuffer)2;
static U attempts,originals,copies,freed,draws,mask,closing;
static U caches,released;
static VkPipelineCache active;
static VkPipeline live;
static const VkGraphicsPipelineCreateInfo *original;
static VkShaderModuleCreateInfo module{};
static f::Module shader;

// Only the SPIR-V records read by the observer, with synthetic IDs.
static std::vector<U> words() {
    U id[9]{};
    std::memcpy(id,"fs.82c4a7015b04e77b768f691b3efe45c7",36);
    std::vector<U> p={0x07230203,0,0,0,0,0xb0007,1};
    p.insert(p.end(),id,id+9);
    p.insert(p.end(),{0x40003,0,0,1});
    for (U op:{190,168}) {
        p.insert(p.end(),{(op==190 ? 0x50000u:0x40000u)|op,1,2,5});
        if (op==190) p.push_back(6);
        p.insert(p.end(),{0x300f7,4,0,0x400fa,2,3,4,0x200f8,3,0x10000|5380});
    }
    return p;
}

static VkResult extensions(VkPhysicalDevice,const char*,U *count,VkExtensionProperties *props) {
    *count=1;
    if (props) std::strcpy(props->extensionName,mode=="absent" ?
        "VK_EXT_other":VK_KHR_PIPELINE_EXECUTABLE_PROPERTIES_EXTENSION_NAME);
    return VK_SUCCESS;
}
static void features(VkPhysicalDevice,VkPhysicalDeviceFeatures2 *p) {
    assert(mode!="absent");
    static_cast<VkPhysicalDevicePipelineExecutablePropertiesFeaturesKHR*>(p->pNext)->pipelineExecutableInfo=1;
}
static VkResult device(VkPhysicalDevice,const VkDeviceCreateInfo *p,const VkAllocationCallbacks*,VkDevice *out) {
    ++attempts;
    if (mode=="retry" && attempts==1) return VK_ERROR_INITIALIZATION_FAILED;
    if (mode=="fallback" && attempts==1) return VK_ERROR_FEATURE_NOT_PRESENT;
    bool enabled=mode!="absent" && mode!="fallback";
    assert(p->enabledExtensionCount==U(1+enabled));
    assert(!std::strcmp(p->ppEnabledExtensionNames[0],"VK_EXT_other"));
    if (enabled) {
        assert(!std::strcmp(p->ppEnabledExtensionNames[1],VK_KHR_PIPELINE_EXECUTABLE_PROPERTIES_EXTENSION_NAME));
        assert(static_cast<const VkPhysicalDevicePipelineExecutablePropertiesFeaturesKHR*>(p->pNext)->pipelineExecutableInfo);
    } else assert(!p->pNext);
    *out=dev;
    return VK_SUCCESS;
}
static VkResult newCache(VkDevice d,const VkPipelineCacheCreateInfo *p,
                         const VkAllocationCallbacks *a,VkPipelineCache *out) {
    assert(d==dev && !a && !active && !live);
    assert(p->sType==VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO);
    assert(!p->flags && !p->pNext && !p->initialDataSize && !p->pInitialData);
    if (mode=="no-cache") return VK_ERROR_OUT_OF_HOST_MEMORY;
    *out=active=VkPipelineCache(uintptr_t(300+(++caches)));
    return VK_SUCCESS;
}
static void freeCache(VkDevice d,VkPipelineCache cache,const VkAllocationCallbacks *a) {
    assert(d==dev && !a && active && active==cache && !live);
    active={};
    ++released;
}

static VkResult create(VkDevice,VkPipelineCache cache,U count,const VkGraphicsPipelineCreateInfo *p,
                       const VkAllocationCallbacks *a,VkPipeline *out) {
    assert(!a && count==1);
    auto *flags=f::find<f::Flags>(p->pNext,VK_STRUCTURE_TYPE_PIPELINE_CREATE_FLAGS_2_CREATE_INFO_KHR);
    bool capture=(flags?flags->flags:p->flags)&VK_PIPELINE_CREATE_CAPTURE_INTERNAL_REPRESENTATIONS_BIT_KHR;
    if (!capture) {
        assert(p==original && !cache && !active);
        *out=VkPipeline(uintptr_t(100+(++originals)));
        return VK_SUCCESS;
    }
    assert(active && cache==active && caches==copies+1 && !live);
    assert(p!=original && p->pStages!=original->pStages);
    auto *m=static_cast<const VkShaderModuleCreateInfo*>(p->pStages[0].pNext);
    assert(m!=&module && m->pCode!=module.pCode && m->codeSize==module.codeSize);
    mask=copies++%4;
    for (U i=0;i<m->codeSize/4;i++) {
        bool nop=((mask&1) && i==shader.pos[0]) || ((mask&2) && i==shader.pos[1]);
        assert(m->pCode[i]==(nop?0x10000u:module.pCode[i]));
    }
    if (mode=="fail" && mask==2) return VK_ERROR_OUT_OF_HOST_MEMORY;
    *out=live=VkPipeline(uintptr_t(200+copies));
    return VK_SUCCESS;
}
static VkResult props(VkDevice,const VkPipelineInfoKHR *p,U *n,VkPipelineExecutablePropertiesKHR *exe) {
    assert(uintptr_t(p->pipeline)>200 && *n);
    *n=1;
    exe->stages=VK_SHADER_STAGE_FRAGMENT_BIT;
    return VK_SUCCESS;
}
static VkResult reps(VkDevice,const VkPipelineExecutableInfoKHR *p,U *n,VkPipelineExecutableInternalRepresentationKHR *r) {
    assert(uintptr_t(p->pipeline)>200 && *n);
    // A successful original control returning only initial NIR is inconclusive.
    if (mode=="stale" && !mask) {
        *n=1;
        std::strcpy(r[0].name,"NIR from SPIRV");
        r[0].isText=VK_TRUE;
        r[0].dataSize=80;
        return VK_SUCCESS;
    }
    assert(*n>=2);
    *n=2;
    bool kill=!(mask&1) || (copies>4 && mask==1);
    for (U i=0;i<2;i++) {
        std::strcpy(r[i].name,i?"IR3 Assembly":"Final NIR");
        r[i].isText=VK_TRUE;
        bool discard=kill || (mode=="negative" && mask==3);
        const char *body=discard ? (i?"(sy)kill p0.x end f0":"uses_discard\nintrinsic demote_if (%5)")
                                 :"no_op instruction only";
        if (mode=="metadata" && !mask && !i) body="intrinsic demote_if (%5)";
        if (mode=="missing" && i) r[i].isText=VK_FALSE;
        if (r[i].pData) {
            assert(r[i].dataSize>std::strlen(body));
            std::strcpy(static_cast<char*>(r[i].pData),body);
        }
        r[i].dataSize=std::strlen(body)+1;
    }
    return VK_SUCCESS;
}
static void destroy(VkDevice,VkPipeline p,const VkAllocationCallbacks*) {
    if (uintptr_t(p)>200) {
        assert(active && p==live);
        live={};
        ++freed;
    }
}
static void closeDevice(VkDevice,const VkAllocationCallbacks*) { ++closing; }
static VkResult begin(VkCommandBuffer,const VkCommandBufferBeginInfo*) { return VK_SUCCESS; }
static void bind(VkCommandBuffer,VkPipelineBindPoint,VkPipeline p) { assert(uintptr_t(p)<200); }
static void draw(VkCommandBuffer,U,U,U,int32_t,U) { ++draws; }
static void multi(VkCommandBuffer,U,const VkMultiDrawIndexedInfoEXT*,U,U,U,const int32_t*) { ++draws; }
static void remember(VkDevice,const VkShaderModuleCreateInfo*,VkShaderModuleIdentifierEXT *id) {
    id->identifierSize=1; id->identifier[0]=42;
}
#define MAP(name,fn) if (View(s)==#name) return reinterpret_cast<PFN_vkVoidFunction>(static_cast<PFN_##name>(fn))
static PFN_vkVoidFunction gdpa(VkDevice,const char *s) {
    MAP(vkCreateGraphicsPipelines,create);
    MAP(vkDestroyPipeline,destroy);
    MAP(vkCreatePipelineCache,newCache);
    MAP(vkDestroyPipelineCache,freeCache);
    MAP(vkCmdBindPipeline,bind);
    MAP(vkCmdDrawIndexed,draw);
    MAP(vkCmdDrawMultiIndexedEXT,multi);
    MAP(vkBeginCommandBuffer,begin);
    MAP(vkGetShaderModuleCreateInfoIdentifierEXT,remember);
    MAP(vkDestroyDevice,closeDevice);
    MAP(vkGetPipelineExecutablePropertiesKHR,props);
    MAP(vkGetPipelineExecutableInternalRepresentationsKHR,reps);
    return nullptr;
}
static PFN_vkVoidFunction gpa(VkInstance,const char *s) {
    MAP(vkGetDeviceProcAddr,gdpa);
    MAP(vkCreateDevice,device);
    MAP(vkGetPhysicalDeviceFeatures2,features);
    MAP(vkEnumerateDeviceExtensionProperties,extensions);
    return nullptr;
}
#undef MAP

int main(int argc,char **argv) {
    if (argc>1) mode=argv[1];
    f::gpa=gpa;
    VkDeviceCreateInfo info{};
    VkPhysicalDeviceFeatures enabledFeatures{};
    enabledFeatures.pipelineStatisticsQuery=mode!="no-stats";
    info.pEnabledFeatures=&enabledFeatures;
    const char *names[]={"VK_EXT_other"};
    info.enabledExtensionCount=1;
    info.ppEnabledExtensionNames=names;
    auto make=PFN_vkCreateDevice(f::instanceProc((VkInstance)1,"vkCreateDevice"));
    auto get=PFN_vkGetDeviceProcAddr(f::instanceProc((VkInstance)1,"vkGetDeviceProcAddr"));
    VkDevice out{};
    if (mode=="retry") assert(make({},&info,nullptr,&out)==VK_ERROR_INITIALIZATION_FAILED);
    assert(make({},&info,nullptr,&out)==VK_SUCCESS && out==dev && f::watched==dev);
    assert(!info.pNext && info.enabledExtensionCount==1 && info.ppEnabledExtensionNames==names);
    assert(get((VkDevice)2,"vkCmdDrawIndexed")==gdpa({},"vkCmdDrawIndexed"));
    assert(get(dev,"vkCmdDrawIndexed")==PFN_vkVoidFunction(f::draw));
    assert(get(dev,"vkCmdDrawMultiIndexedEXT")==PFN_vkVoidFunction(f::multi));
    assert(f::driver.stats==(mode!="no-stats"));
    bool enabled=mode!="absent" && mode!="fallback" && mode!="no-cache";
    bool ok=enabled && mode!="fail" && mode!="missing" && mode!="negative" && mode!="stale" && mode!="metadata";

    auto v=words();
    module.sType=VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
    module.pCode=v.data(); module.codeSize=v.size()*4;
    shader=f::identify(module);
    assert(shader.testable() && shader.ps==0);
    v[5]=0; assert(f::identify(module).ps<0); v[5]=0xb0007;
    v[shader.pos[0]-2]=0x200f9; assert(!f::identify(module).testable()); v[shader.pos[0]-2]=0x200f8;
    VkFormat rgb=VK_FORMAT_A2R10G10B10_UNORM_PACK32;
    VkFormat formats[]={rgb,rgb,rgb,VK_FORMAT_R16_SFLOAT};
    VkPipelineRenderingCreateInfo rt{};
    rt.sType=VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO;
    rt.pColorAttachmentFormats=formats; rt.colorAttachmentCount=4;
    VkSpecializationMapEntry entry{0,0,4};
    U c=7;
    VkSpecializationInfo spec{1,&entry,4,&c};
    VkPipelineShaderStageCreateInfo stage{};
    stage.stage=VK_SHADER_STAGE_FRAGMENT_BIT; stage.pNext=&module; stage.pSpecializationInfo=&spec;
    VkGraphicsPipelineCreateInfo p{};
    p.pNext=&rt; p.stageCount=1; p.pStages=&stage; p.layout=(VkPipelineLayout)1; p.basePipelineIndex=-1;
    auto build=[&](const VkGraphicsPipelineCreateInfo &q) {
        original=&q;
        VkPipeline result{};
        assert(f::create(dev,{},1,&q,nullptr,&result)==VK_SUCCESS);
        assert(result && uintptr_t(result)<200 && v==words() && !p.flags);
        return result;
    };
    auto use=[](VkPipeline pipe) { f::bind(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipe); };
    c=6; build(p); c=7;
    rt.colorAttachmentCount=3; use(build(p)); rt.colorAttachmentCount=4;
    assert(!copies && f::current.label.ps<0);
    auto fast=build(p);
    use(fast);
    f::draw((VkCommandBuffer)3,3,1,0,0,0);
    f::draw(cmd,0,1,0,0,0);
    f::draw(cmd,3,1,0,0,0);
    f::begin(cmd,nullptr);
    f::draw(cmd,3,1,0,0,0);
    assert(f::recorded[0][0][ok]==1 && !f::recorded[0][0][!ok]);
    f::destroy(dev,fast,nullptr);
    use(fast);
    assert(f::current.label.ps<0);
    use(build(p));
    f::draw(cmd,3,1,0,0,0);
    assert(f::recorded[0][0][0]==(ok?1u:2u));
    assert(copies==(enabled?4u:0u));

    VkShaderModuleIdentifierEXT id{};
    f::remember(dev,&module,&id);
    f::Flags flags{VK_STRUCTURE_TYPE_PIPELINE_CREATE_FLAGS_2_CREATE_INFO_KHR,&rt,VK_PIPELINE_CREATE_2_LIBRARY_BIT_KHR};
    VkGraphicsPipelineLibraryCreateInfoEXT lib{VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_LIBRARY_CREATE_INFO_EXT,&flags,
        VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_SHADER_BIT_EXT};
    p.pNext=&lib; stage.pSpecializationInfo=nullptr;
    auto fs=build(p);
    assert(flags.flags==VK_PIPELINE_CREATE_2_LIBRARY_BIT_KHR && stage.pNext==&module);
    VkPipelineShaderStageModuleIdentifierCreateInfoEXT key{
        VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_MODULE_IDENTIFIER_CREATE_INFO_EXT,nullptr,1,id.identifier};
    stage.pNext=&key;
    auto warm=build(p);
    assert(f::catalog.at(warm).ps==0);
    VkPipeline libs[]={(VkPipeline)5,(VkPipeline)6,fs,(VkPipeline)7};
    VkPipelineLibraryCreateInfoKHR link{VK_STRUCTURE_TYPE_PIPELINE_LIBRARY_CREATE_INFO_KHR,nullptr,4,libs};
    VkGraphicsPipelineCreateInfo q{};
    q.pNext=&link;
    use(build(q)); assert(f::current.label.ps<0);
    p.stageCount=0; p.pStages=nullptr;
    lib.flags=VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_OUTPUT_INTERFACE_BIT_EXT;
    libs[3]=build(p);
    use(build(q));
    VkMultiDrawIndexedInfoEXT draws2[]={{0,0,0},{0,3,0}};
    f::multi(cmd,2,draws2,1,0,sizeof(*draws2),nullptr);
    assert(f::recorded[0][1][ok]==1 && !f::recorded[0][1][!ok]);
    libs[2]=warm;
    use(build(q));
    f::draw(cmd,3,1,0,0,0);
    assert(f::recorded[0][1][0]==(ok?1u:2u));
    f::destroy(dev,libs[3],nullptr);
    use(build(q)); assert(f::current.label.ps<0);
    assert(copies==(enabled?8u:0u) && freed==copies-(mode=="fail"?2:0));
    assert(copies==caches && released==caches && !active && !live);
    assert(draws==7 && originals==11);
    f::close(dev,nullptr);
    assert(!f::watched && closing==1 && f::catalog.empty() && f::outputs.empty());
}
