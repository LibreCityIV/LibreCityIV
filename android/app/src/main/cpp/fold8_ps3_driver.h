#pragma once

// Private Lab3 observer for DXVK 19ed75f. Submit only the game's pipeline.
// Query internal representations on temporary pipelines, never on game
// handles. No SPIR-V, driver text or Vulkan handle is written to the log.
#include <vulkan/vulkan_core.h>
#include <atomic>
#include <cstring>
#include <memory>
#include <mutex>
#include <new>
#include <string_view>
#include <unordered_map>
#include <unordered_set>

namespace fold_ps3 {
using U = uint32_t;
using View = std::string_view;
using Flags = VkPipelineCreateFlags2CreateInfoKHR;
constexpr U sizes[] = {600,1068,916,1232};

// OpSource filename tags, for identification only. In D3D9DeviceEx::
// CreateShaderModule these are "fs." + MD5(SM3 || D3D9ShaderOptions).
// For each program use Cartesian product SWVP=0..1, float=0..2, force=0..1.
inline int tag(View name) {
    if (name.size()!=35 || !name.starts_with("fs.")) return -1;
    static constexpr View names[] = {
        "82c4a7015b04e77b768f691b3efe45c7"
        "d77ba466e892f6637eeb93297df2e25d"
        "7f9751fe27d8d419d0368b1c93fba7b5"
        "9a393952a3ceda7ec6b3d4ce068c42d9"
        "fc8d772b53cf68acf46013d93ffa434d"
        "d8780e61248cb35e87f2d87b320df2cb"
        "1dc9ff3582770384b1745ff6dd77e166"
        "9dd35f211814855cc5d18484a09c1df0"
        "20a87317a3e50eee22bec2b9184da527"
        "0060fd9b205c3bde334e4799f4e3374f"
        "b2d40e3b0bf44aa07906dbd617b4cc0a"
        "453fb55b493ed341b012988ec582556f",
        "f3367f625f24785f7f7580fcd8f047ed"
        "6df49c69bdd8d72bf4cc9f5417bceaae"
        "00ffabb5156326102670f56505d45b67"
        "b7165dfdbf6346fc3938b421c830a63f"
        "f849693c56ddc1b83fdbd23431c4bb90"
        "35d2b0c2fa1f549400657e092212c121"
        "87e72dcf0ba1af670ef8fc24939823c2"
        "9102c11aa96716d3b19294cd5981f8b0"
        "81f73904aa2bb00c1d82961b212dffc8"
        "628714ec8f8f11109df14f8817fe1d69"
        "ea988cdea6cb35d6a057622c29db9dcb"
        "503c1b49df0f8ca17c738e9ca3385749",
        "f23513c58e811e936cf765191486afb7"
        "5e9c38387df5d766110143d03d1f7c8e"
        "ff952a7b4dc6ac72e278022c2de41e56"
        "621fccfa5055dc2a875dc5a8c4cbefcb"
        "466030728527da0ecbec9681d268b563"
        "a2845acef7f8b7b8b4e4c790adccc5be"
        "4d6566e73bc892bd5a0bfd67da1b4292"
        "a86cbfc19ffaa018263c2c884eb75690"
        "d77cef7303470ca6738abd36eba13d7e"
        "9569148ce69638e1c69814418f24cd9e"
        "040a3e919545f25f797e2b582e6bc5d8"
        "420a152877216a160d422188b3842650",
        "8a179c30e6b4c75d5ed6abea67091f5a"
        "7f2c79c933d826c578873b0787af8b88"
        "4dda934b07478e8dc470371e003060c8"
        "e6161e1c919979c3f12df627dccc45b9"
        "07c7b4567d15fbca950ac0332eeba82f"
        "a1f54a8a555bfb33253342d10cdc532e"
        "3634ad43a2f570c16406ed08696a5bea"
        "64d85f6e1c331781a841255e252399ca"
        "cc5dd4ce689fe521e7b2a808d2d5eeaf"
        "8613f752b6eb840050d2d827f06d0090"
        "5d59bfa81d0db7b0272574e753b4293a"
        "8f5949f03e759d2b4208068b1ad3b227",
    };
    for (int i=0;i<4;i++) {
        for (size_t j=0;j<names[i].size();j+=32)
            if (names[i].substr(j,32)==name.substr(3)) return i;
    }
    return -1;
}

struct Module {
    int ps=-1;
    U pos[2]{}, condition[2]{}, demotes=0;
    bool testable() const {
        return ps>=0 && demotes==2 && condition[0]==190 && condition[1]==168;
    }
};

inline Module identify(const VkShaderModuleCreateInfo &m) {
    const U *p=m.pCode;
    if (!p || m.codeSize<20 || m.codeSize>262144 || m.codeSize%4 || p[0]!=0x07230203) return {};
    U n=U(m.codeSize/4),file=0,last[4]{};
    int id=-1;
    Module mod;
    for (U i=5;i<n;) {
        const U op=p[i]&65535, len=p[i]>>16;
        if (!len || len>n-i) return {};
        if (op==7 && len==11 && p[i+1] && !(p[i+10]>>24)) {
            const int found=tag(View(reinterpret_cast<const char*>(p+i+2),35));
            if (found>=0) { id=found; file=p[i+1]; }
        }
        if (op==3 && len>=4 && file && p[i+3]==file) mod.ps=id;
        if (op==5380) {
            if (len!=1 || mod.demotes>=2) return {};
            const U k=mod.demotes++;
            mod.pos[k]=i;
            // OpFOrdGreaterThanEqual or OpLogicalNot, OpSelectionMerge,
            // OpBranchConditional, OpLabel, OpDemoteToHelperInvocation.
            const U c=last[0],merge=last[1],br=last[2],label=last[3];
            if (c && merge-c>=4 && br-merge==3 && label-br>=4 && i-label==2 &&
                (p[merge]&65535)==247 && (p[br]&65535)==250 && (p[label]&65535)==248 &&
                p[br+1]==p[c+2] && p[br+2]==p[label+1] && p[br+3]==p[merge+1])
                mod.condition[k]=p[c]&65535;
        }
        last[0]=last[1];last[1]=last[2];last[2]=last[3];last[3]=i;
        i+=len;
    }
    return mod;
}

template<class T> inline const T* find(const void *p, VkStructureType type) {
    for (auto *s=static_cast<const VkBaseInStructure*>(p);s;s=s->pNext)
        if (s->sType==type) return reinterpret_cast<const T*>(s);
    return nullptr;
}

inline int common(const VkSpecializationInfo *spec) {
    if (!spec || !spec->pData) return -1;
    for (U i=0;i<spec->mapEntryCount;i++) {
        auto &e=spec->pMapEntries[i];
        if (!e.constantID && e.size==4 && e.offset<=spec->dataSize && spec->dataSize-e.offset>=4) {
            U word;
            std::memcpy(&word,static_cast<const char*>(spec->pData)+e.offset,4);
            return int(word&7);
        }
    }
    return -1;
}

struct Result {
    int nir=-1,ir3=-1,discardTag=-1,reports=-1;
    U nirBytes=0,ir3Bytes=0;
};
inline int countOps(View text,bool assembly) {
    // Only whole instruction words, not shader metadata such as uses_discard.
    auto ident=[](char c){ return c=='_' || (c>='a'&&c<='z') || (c>='A'&&c<='Z') || (c>='0'&&c<='9'); };
    int n=0;
    for (size_t i=0;i<text.size();) {
        if (!ident(text[i])) { ++i;continue; }
        size_t first=i;
        while (i<text.size() && ident(text[i])) ++i;
        auto t=text.substr(first,i-first);
        if (t=="kill" || (!assembly && (t=="demote" || t=="demote_if" || t=="discard" ||
            t=="discard_if" || t=="terminate" || t=="terminate_if"))) ++n;
    }
    return n;
}

struct Driver {
    PFN_vkCreateGraphicsPipelines create{};
    PFN_vkDestroyPipeline destroy{};
    PFN_vkCreatePipelineCache newCache{};
    PFN_vkDestroyPipelineCache freeCache{};
    PFN_vkGetPipelineExecutablePropertiesKHR props{};
    PFN_vkGetPipelineExecutableInternalRepresentationsKHR representations{};
    PFN_vkCmdBindPipeline bind{};
    PFN_vkCmdDrawIndexed draw{};
    PFN_vkCmdDrawMultiIndexedEXT multi{};
    PFN_vkBeginCommandBuffer begin{};
    PFN_vkGetShaderModuleCreateInfoIdentifierEXT identifier{};
    PFN_vkDestroyDevice close{};
    bool enabled=false,stats=false;
};
inline Driver driver;

inline Result inspect(VkDevice dev,VkPipeline pipeline) {
    VkPipelineInfoKHR info{VK_STRUCTURE_TYPE_PIPELINE_INFO_KHR,nullptr,pipeline};
    VkPipelineExecutablePropertiesKHR exe[12]{};
    U count=12,fs=~0u;
    for (auto &x:exe) x.sType=VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_PROPERTIES_KHR;
    if (driver.props(dev,&info,&count,exe)!=VK_SUCCESS) return {};
    for (U i=0;i<count;i++) if (exe[i].stages&VK_SHADER_STAGE_FRAGMENT_BIT) {
        if (fs!=~0u || exe[i].stages!=VK_SHADER_STAGE_FRAGMENT_BIT) return {};
        fs=i;
    }
    if (fs==~0u) return {};
    VkPipelineExecutableInfoKHR sub{VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_INFO_KHR,nullptr,pipeline,fs};
    VkPipelineExecutableInternalRepresentationKHR data[8]{};
    for (auto &rep:data) rep.sType=VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_INTERNAL_REPRESENTATION_KHR;
    U size=8;
    if (driver.representations(dev,&sub,&size,data)!=VK_SUCCESS) return {};
    std::unique_ptr<char[]> text[8];
    size_t lengths[8]{};
    for (U i=0;i<size;i++) {
        auto &r=data[i];
        if (!r.isText || (std::strcmp(r.name,"Final NIR") && std::strcmp(r.name,"IR3 Assembly"))) continue;
        if (r.dataSize<16 || r.dataSize>1024*1024) return {};
        lengths[i]=r.dataSize;
        text[i].reset(new(std::nothrow) char[r.dataSize]{});
        if (!text[i]) return {};
        r.pData=text[i].get();
    }
    U actual=size;
    if (driver.representations(dev,&sub,&actual,data)!=VK_SUCCESS || actual!=size) return {};
    Result result;
    result.reports=int(actual);
    for (U i=0;i<size;i++) if (text[i]) {
        const size_t n=strnlen(text[i].get(),lengths[i]);
        if (n<16 || n==lengths[i]) return {};
        View body(text[i].get(),n);
        if (!std::strcmp(data[i].name,"Final NIR")) {
            if (result.nir>=0) return {};
            result.nir=countOps(body,false);
            result.nirBytes=U(n);
            // Presence of the printed name only. Interpret against masks 0 and 3.
            result.discardTag=int(body.find("uses_discard")!=View::npos);
        }
        if (!std::strcmp(data[i].name,"IR3 Assembly")) {
            if (result.ir3>=0) return {};
            result.ir3=countOps(body,true);
            result.ir3Bytes=U(n);
        }
    }
    return result;
}

struct Label {
    int ps=-1,alpha=-1;
    bool library=false;
    U serial=0;
};
inline std::mutex mutex;
inline std::unordered_map<VkPipeline,Label> catalog;
inline std::unordered_set<VkPipeline> outputs;
inline VkShaderModuleIdentifierEXT ids[4]{};
inline U next=0;
inline std::atomic<U> first[4][2]{}, paired[4][2]{}, recorded[4][2][2]{};

inline void VKAPI_CALL remember(VkDevice dev,const VkShaderModuleCreateInfo *src,VkShaderModuleIdentifierEXT *id) {
    driver.identifier(dev,src,id);
    auto m=identify(*src);
    if (m.ps>=0 && id->identifierSize && id->identifierSize<=VK_MAX_SHADER_MODULE_IDENTIFIER_SIZE_EXT) {
        std::lock_guard lock(mutex);
        ids[m.ps]=*id;
    }
}

inline bool geometry(const void *p) {
    auto *rt=find<VkPipelineRenderingCreateInfo>(p,VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO);
    if (!rt || rt->colorAttachmentCount!=4 || !rt->pColorAttachmentFormats) return false;
    for (U i=0;i<4;i++) if (rt->pColorAttachmentFormats[i]!=(i==3 ?
        VK_FORMAT_R16_SFLOAT:VK_FORMAT_A2R10G10B10_UNORM_PACK32)) return false;
    return true;
}

inline void probe(VkDevice dev,const VkGraphicsPipelineCreateInfo &game,U index,
                  const VkShaderModuleCreateInfo &module,const Module &m,const Label &label) {
    if (!driver.enabled || !m.testable() || game.stageCount>2 || module.pNext ||
        game.pStages[index].pNext!=&module || game.pStages[index].module ||
        (!label.library && label.alpha!=7)) return;
    // Only the two exact chains used in this build. Never point an output
    // structure (e.g. pipeline feedback) from a probe at caller-owned memory.
    VkGraphicsPipelineCreateInfo clone=game;
    VkGraphicsPipelineLibraryCreateInfoEXT lib{};
    Flags flags{};
    const void *head=game.pNext;
    if (label.library) {
        auto *p=find<VkGraphicsPipelineLibraryCreateInfoEXT>(head,VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_LIBRARY_CREATE_INFO_EXT);
        if (!p || p!=head || p->flags!=VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_SHADER_BIT_EXT) return;
        lib=*p;
        head=lib.pNext;
        clone.pNext=&lib;
    }
    const auto *old=find<Flags>(head,VK_STRUCTURE_TYPE_PIPELINE_CREATE_FLAGS_2_CREATE_INFO_KHR);
    if (old) {
        if (old!=head) return;
        flags=*old;
        flags.flags|=VK_PIPELINE_CREATE_2_CAPTURE_INTERNAL_REPRESENTATIONS_BIT_KHR;
        if (label.library) lib.pNext=&flags; else clone.pNext=&flags;
        head=old->pNext;
    } else {
        clone.flags|=VK_PIPELINE_CREATE_CAPTURE_INTERNAL_REPRESENTATIONS_BIT_KHR;
    }
    auto *rt=find<VkPipelineRenderingCreateInfo>(head,VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO);
    if (!rt || rt!=head || rt->pNext || game.renderPass || game.basePipelineHandle ||
        !game.layout || game.basePipelineIndex!=-1) return;
    VkPipelineShaderStageCreateInfo stages[2]{};
    for (U i=0;i<game.stageCount;i++) stages[i]=game.pStages[i];
    clone.pStages=stages;
    VkShaderModuleCreateInfo local=module;
    std::unique_ptr<U[]> code(new(std::nothrow) U[module.codeSize/4]);
    U zero=0;
    if (!code || !first[m.ps][label.library].compare_exchange_strong(zero,label.serial)) return;
    stages[index].pNext=&local;
    local.pCode=code.get();
    bool complete=true;
    // Two single-word OpDemoteToHelperInvocation instructions. Exercise the
    // full 2x2 matrix on unbound copies. The game's shader never changes.
    for (U mask=0;mask<4;mask++) {
        std::memcpy(code.get(),module.pCode,module.codeSize);
        for (U i=0;i<2;i++) if (mask&(1u<<i)) code[m.pos[i]]=0x00010000u; // OpNop
        // Turnip may skip lookup on capture but return an older object on
        // insertion into the device cache. Isolate each probe, including
        // byte-identical mask 0. Never seed, merge or export this cache.
        VkPipelineCacheCreateInfo empty{};
        empty.sType=VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO;
        VkPipelineCache cache=VK_NULL_HANDLE;
        VkResult hr=driver.newCache(dev,&empty,nullptr,&cache);
        const bool isolated=hr==VK_SUCCESS && cache;
        Result r;
        if (isolated) {
            VkPipeline test=VK_NULL_HANDLE;
            hr=driver.create(dev,cache,1,&clone,nullptr,&test);
            if (hr==VK_SUCCESS && test) r=inspect(dev,test);
            if (test) driver.destroy(dev,test,nullptr);
            driver.freeCache(dev,cache,nullptr);
        }
        if (r.ir3<0 || r.nir<0 || ((r.ir3>0)!=(r.nir>0)) || r.discardTag!=int(r.ir3>0) ||
            (!(mask&1) && !r.ir3) || (mask==3 && r.ir3)) complete=false;
        __android_log_print(ANDROID_LOG_INFO,"Fold8PS3",
            "compile id=%u ps=%u lib=%u alpha=%d mask=%u result=%d nir=%d bytes=%u ir3=%d size=%u discardTag=%d"
            " isolated=%u reports=%d stats=%u",
            label.serial,sizes[m.ps],U(label.library),label.alpha,mask,int(hr),r.nir,r.nirBytes,r.ir3,r.ir3Bytes,r.discardTag,
            U(isolated),r.reports,U(driver.stats));
        if (!isolated || hr==VK_ERROR_DEVICE_LOST) break;
    }
    if (complete) paired[m.ps][label.library].store(label.serial);
}

inline void created(VkDevice dev,const VkGraphicsPipelineCreateInfo &p,VkPipeline pipeline) {
    if (!pipeline) return;
    const auto *lib=find<VkGraphicsPipelineLibraryCreateInfoEXT>(
        p.pNext,VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_LIBRARY_CREATE_INFO_EXT);
    if (!p.stageCount) {
        if (lib && lib->flags==VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_OUTPUT_INTERFACE_BIT_EXT &&
            geometry(p.pNext)) {
            std::lock_guard lock(mutex);
            outputs.insert(pipeline);
            return;
        }
        // A linked GPL pipeline has no stage records. Follow its fragment
        // library by handle, even when pNext begins with a Flags2 structure.
        auto *link=find<VkPipelineLibraryCreateInfoKHR>(p.pNext,VK_STRUCTURE_TYPE_PIPELINE_LIBRARY_CREATE_INFO_KHR);
        if (!link || link->libraryCount!=4) return;
        std::lock_guard lock(mutex);
        auto it=catalog.find(link->pLibraries[2]);
        if (it!=catalog.end() && it->second.library && outputs.contains(link->pLibraries[3]))
            catalog.emplace(pipeline,it->second);
        return;
    }
    if (lib ? lib->flags!=VK_GRAPHICS_PIPELINE_LIBRARY_FRAGMENT_SHADER_BIT_EXT : !geometry(p.pNext)) return;
    for (U i=0;i<p.stageCount;i++) {
        const auto &s=p.pStages[i];
        if (s.stage!=VK_SHADER_STAGE_FRAGMENT_BIT) continue;
        const auto *mod=find<VkShaderModuleCreateInfo>(s.pNext,VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO);
        const auto *id=find<VkPipelineShaderStageModuleIdentifierCreateInfoEXT>(s.pNext,
            VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_MODULE_IDENTIFIER_CREATE_INFO_EXT);
        Module m;
        if (mod) m=identify(*mod);
        else if (id && id->identifierSize && id->identifierSize<=VK_MAX_SHADER_MODULE_IDENTIFIER_SIZE_EXT) {
            std::lock_guard lock(mutex);
            for (int j=0;j<4;j++) if (ids[j].identifierSize==id->identifierSize &&
                !std::memcmp(ids[j].identifier,id->pIdentifier,id->identifierSize)) m.ps=j;
        }
        if (m.ps<0) return;
        Label l{m.ps,common(s.pSpecializationInfo),lib!=nullptr};
        {
            std::lock_guard lock(mutex);
            l.serial=++next;
            catalog.emplace(pipeline,l);
        }
        __android_log_print(ANDROID_LOG_INFO,"Fold8PS3",
            "module id=%u ps=%u lib=%u alpha=%d code=%u demotes=%u conditions=%u,%u",
            l.serial,sizes[l.ps],U(l.library),l.alpha,U(mod!=nullptr),m.demotes,m.condition[0],m.condition[1]);
        if (mod) probe(dev,p,i,*mod,m,l);
        return;
    }
}

inline VkResult VKAPI_CALL create(VkDevice d,VkPipelineCache cache,U n,const VkGraphicsPipelineCreateInfo *infos,
                                 const VkAllocationCallbacks *a,VkPipeline *pipes) {
    VkResult hr=driver.create(d,cache,n,infos,a,pipes);
    if (hr==VK_SUCCESS && !a && !cache && n==1) created(d,*infos,*pipes);
    return hr;
}
inline void VKAPI_CALL destroy(VkDevice d,VkPipeline pipeline,const VkAllocationCallbacks *a) {
    { std::lock_guard lock(mutex); catalog.erase(pipeline); outputs.erase(pipeline); }
    driver.destroy(d,pipeline,a);
}

struct Current { VkCommandBuffer cmd{}; Label label{}; };
inline thread_local Current current;
inline VkResult VKAPI_CALL begin(VkCommandBuffer cmd,const VkCommandBufferBeginInfo *info) {
    current={};
    return driver.begin(cmd,info);
}
inline void VKAPI_CALL bind(VkCommandBuffer cmd,VkPipelineBindPoint point,VkPipeline pipe) {
    driver.bind(cmd,point,pipe);
    if (point!=VK_PIPELINE_BIND_POINT_GRAPHICS) return;
    current={};
    std::lock_guard lock(mutex);
    auto it=catalog.find(pipe);
    if (it!=catalog.end()) current={cmd,it->second};
}
inline void indexed(VkCommandBuffer cmd) {
    if (cmd!=current.cmd || current.label.ps<0) return;
    const auto &l=current.label;
    const bool ok=paired[l.ps][l.library].load()==l.serial;
    const U n=++recorded[l.ps][l.library][ok];
    if (n==1 || !(n%8192)) __android_log_print(ANDROID_LOG_INFO,"Fold8PS3",
        "indexed id=%u ps=%u lib=%u alpha=%d paired=%u n=%u",
        l.serial,sizes[l.ps],U(l.library),l.alpha,U(ok),n);
}
inline void VKAPI_CALL draw(VkCommandBuffer cmd,U indexCount,U instances,U lo,int32_t base,U firstInstance) {
    driver.draw(cmd,indexCount,instances,lo,base,firstInstance);
    if (indexCount && instances) indexed(cmd);
}
inline void VKAPI_CALL multi(VkCommandBuffer cmd,U n,const VkMultiDrawIndexedInfoEXT *p,
                             U instances,U firstInstance,U stride,const int32_t *offset) {
    driver.multi(cmd,n,p,instances,firstInstance,stride,offset);
    if (instances && stride==sizeof(*p))
        for (U i=0;i<n;i++) if (p[i].indexCount) { indexed(cmd); break; }
}

inline PFN_vkGetInstanceProcAddr gpa{};
inline PFN_vkGetDeviceProcAddr gdpa{};
inline PFN_vkCreateDevice makeDevice{};
inline PFN_vkGetPhysicalDeviceFeatures2 features{};
inline PFN_vkEnumerateDeviceExtensionProperties extensions{};
inline std::atomic<VkDevice> watched{};
inline std::atomic<bool> claimed{false};
inline std::once_flag resolve;

inline bool available(VkPhysicalDevice gpu) {
    if (!features || !extensions) return false;
    U n=0;
    if (extensions(gpu,nullptr,&n,nullptr)!=VK_SUCCESS || !n || n>2048) return false;
    std::unique_ptr<VkExtensionProperties[]> list(new(std::nothrow) VkExtensionProperties[n]);
    if (!list || extensions(gpu,nullptr,&n,list.get())!=VK_SUCCESS) return false;
    bool supported=false;
    for (U i=0;i<n;i++)
        if (!std::strcmp(list[i].extensionName,VK_KHR_PIPELINE_EXECUTABLE_PROPERTIES_EXTENSION_NAME)) supported=true;
    if (!supported) return false;
    VkPhysicalDevicePipelineExecutablePropertiesFeaturesKHR f{};
    f.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PIPELINE_EXECUTABLE_PROPERTIES_FEATURES_KHR;
    VkPhysicalDeviceFeatures2 all{};
    all.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2;
    all.pNext=&f;
    features(gpu,&all);
    return f.pipelineExecutableInfo;
}

inline VkResult VKAPI_CALL device(VkPhysicalDevice gpu,const VkDeviceCreateInfo *src,
                                 const VkAllocationCallbacks *a,VkDevice *out) {
    if (!gdpa || claimed.exchange(true)) return makeDevice(gpu,src,a,out);
    auto info=*src;
    const char *names[512];
    const char *name=VK_KHR_PIPELINE_EXECUTABLE_PROPERTIES_EXTENSION_NAME;
    VkPhysicalDevicePipelineExecutablePropertiesFeaturesKHR f{};
    f.sType=VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PIPELINE_EXECUTABLE_PROPERTIES_FEATURES_KHR;
    const auto *existing=find<VkPhysicalDevicePipelineExecutablePropertiesFeaturesKHR>(info.pNext,f.sType);
    bool enabled=false;
    if (info.enabledExtensionCount<512 && available(gpu)) {
        bool have=false;
        for (U i=0;i<info.enabledExtensionCount;i++) {
            names[i]=info.ppEnabledExtensionNames[i];
            if (!std::strcmp(names[i],name)) have=true;
        }
        if (!existing) {
            f.pNext=const_cast<void*>(info.pNext);
            f.pipelineExecutableInfo=VK_TRUE;
            info.pNext=&f;
            if (!have) names[info.enabledExtensionCount++]=name;
            info.ppEnabledExtensionNames=names;
            enabled=true;
        } else enabled=have && existing->pipelineExecutableInfo;
    }
    VkResult hr=makeDevice(gpu,enabled?&info:src,a,out);
    if (enabled && !existing && (hr==VK_ERROR_EXTENSION_NOT_PRESENT || hr==VK_ERROR_FEATURE_NOT_PRESENT)) {
        enabled=false;
        hr=makeDevice(gpu,src,a,out);
    }
    if (hr!=VK_SUCCESS) { claimed.store(false); return hr; }
    auto d=*out;
#define PS3_LOAD(member,fn) driver.member=reinterpret_cast<PFN_##fn>(gdpa(d,#fn))
    PS3_LOAD(create,vkCreateGraphicsPipelines);
    PS3_LOAD(destroy,vkDestroyPipeline);
    PS3_LOAD(identifier,vkGetShaderModuleCreateInfoIdentifierEXT);
    PS3_LOAD(bind,vkCmdBindPipeline);
    PS3_LOAD(draw,vkCmdDrawIndexed);
    PS3_LOAD(multi,vkCmdDrawMultiIndexedEXT);
    PS3_LOAD(begin,vkBeginCommandBuffer);
    PS3_LOAD(close,vkDestroyDevice);
    if (enabled) {
        PS3_LOAD(newCache,vkCreatePipelineCache);
        PS3_LOAD(freeCache,vkDestroyPipelineCache);
        PS3_LOAD(props,vkGetPipelineExecutablePropertiesKHR);
        PS3_LOAD(representations,vkGetPipelineExecutableInternalRepresentationsKHR);
    }
#undef PS3_LOAD
    driver.enabled=enabled && driver.newCache && driver.freeCache && driver.props && driver.representations;
    // Report the optional feature requested by DXVK. No change or query here.
    const auto *v2=find<VkPhysicalDeviceFeatures2>(src->pNext,VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2);
    driver.stats=v2 ? v2->features.pipelineStatisticsQuery :
        src->pEnabledFeatures && src->pEnabledFeatures->pipelineStatisticsQuery;
    if (driver.create && driver.destroy && driver.bind && driver.draw && driver.begin && driver.close)
        watched.store(d);
    __android_log_print(ANDROID_LOG_INFO,"Fold8PS3","device tracking=%u capture=%u",
                        U(watched.load()==d),U(driver.enabled));
    return hr;
}
inline void VKAPI_CALL close(VkDevice d,const VkAllocationCallbacks *a) {
    watched.store(VK_NULL_HANDLE);
    { std::lock_guard lock(mutex); catalog.clear(); outputs.clear(); }
    driver.close(d,a);
}
inline PFN_vkVoidFunction VKAPI_CALL deviceProc(VkDevice d,const char *name) {
    auto fn=gdpa(d,name);
    if (!fn || d!=watched.load()) return fn;
#define PS3_WRAP(str,cb) if (!std::strcmp(name,#str)) return reinterpret_cast<PFN_vkVoidFunction>(static_cast<PFN_##str>(cb))
    PS3_WRAP(vkCreateGraphicsPipelines,create);
    PS3_WRAP(vkDestroyPipeline,destroy);
    PS3_WRAP(vkCmdBindPipeline,bind);
    PS3_WRAP(vkCmdDrawIndexed,draw);
    if (driver.multi) PS3_WRAP(vkCmdDrawMultiIndexedEXT,multi);
    PS3_WRAP(vkBeginCommandBuffer,begin);
    PS3_WRAP(vkDestroyDevice,close);
    if (driver.identifier) PS3_WRAP(vkGetShaderModuleCreateInfoIdentifierEXT,remember);
    return fn;
}
inline PFN_vkVoidFunction VKAPI_CALL instanceProc(VkInstance inst,const char *name) {
    auto fn=gpa(inst,name);
    if (!inst || !fn) return fn;
    std::call_once(resolve,[&]{
        gdpa=reinterpret_cast<PFN_vkGetDeviceProcAddr>(gpa(inst,"vkGetDeviceProcAddr"));
        makeDevice=reinterpret_cast<PFN_vkCreateDevice>(gpa(inst,"vkCreateDevice"));
        features=reinterpret_cast<PFN_vkGetPhysicalDeviceFeatures2>(gpa(inst,"vkGetPhysicalDeviceFeatures2"));
        extensions=reinterpret_cast<PFN_vkEnumerateDeviceExtensionProperties>(gpa(inst,"vkEnumerateDeviceExtensionProperties"));
    });
    if (makeDevice) PS3_WRAP(vkCreateDevice,device);
    if (gdpa) PS3_WRAP(vkGetDeviceProcAddr,deviceProc);
#undef PS3_WRAP
    return fn;
}
} // namespace fold_ps3
