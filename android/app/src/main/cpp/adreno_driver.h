#pragma once

#include <string>

namespace gta4::android {
// Load the APK's verified driver before DXVK starts. Empty result means success.
std::string LoadBundledTurnip(const std::string &native_lib_dir, const std::string &data_dir);
}

// DXVK resolves these exports dynamically.
extern "C" {
void *gta4_android_get_vk_instance_proc_addr(void);
void *gta4_android_get_vulkan_handle(void);
int gta4_android_is_using_turnip(void);
}
