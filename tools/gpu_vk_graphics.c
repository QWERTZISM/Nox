/* gpu_vk_graphics.c -- Item 21 group C: minimal Vulkan OFFSCREEN graphics
 * runner (correctness only).
 *
 * Renders one fullscreen-style draw (3 vertices, no vertex buffers, no
 * descriptor sets) with a vertex + fragment SPIR-V pair into an RGBA8
 * offscreen image, copies it to host memory, and writes raw RGBA bytes.
 *
 * CORRECTNESS ONLY: this program makes no speed, vendor, or CUDA claim and
 * prints no timing.  It prefers a CPU-type physical device and labels the
 * device it actually used; on the item-21 test host that is Mesa lavapipe,
 * a software renderer.  There is no window and no swapchain (labelled
 * remainder: offscreen only).
 *
 * CLI:
 *   gpu_vk_graphics VERT.spv FRAG.spv W H OUT.rgba [--push PUSH.bin]
 *                   [--entry-vertex NAME] [--entry-fragment NAME]
 * Entry points default to "main".  Push-constant bytes, when given, are
 * pushed to both stages (range size = file size, at least 4 bytes; a
 * 4-byte zero range is declared when no file is given so shaders that
 * declare a small push block still create a pipeline, with undefined
 * values -- labelled: supply --push for such shaders).
 *
 * Build (headers from user-local libvulkan-dev extract, system loader):
 *   cc -O2 -I$HOME/workspace/toolchains/vulkan-dev/usr/include \
 *      tools/gpu_vk_graphics.c \
 *      /usr/lib/x86_64-linux-gnu/libvulkan.so.1 -o gpu_vk_graphics
 * Exit status is nonzero on any error.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <vulkan/vulkan.h>

static const char *g_stage = "init";

static int fail(VkResult r) {
    fprintf(stderr, "gpu_vk_graphics: error at %s: VkResult %d\n",
            g_stage, (int)r);
    return 1;
}

static uint8_t *read_file(const char *path, size_t *out_len) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (n < 0) { fclose(f); return NULL; }
    uint8_t *buf = malloc(n ? (size_t)n : 1);
    if (!buf) { fclose(f); return NULL; }
    if (n && fread(buf, 1, (size_t)n, f) != (size_t)n) {
        free(buf); fclose(f); return NULL;
    }
    fclose(f);
    *out_len = (size_t)n;
    return buf;
}

static uint32_t find_memory(VkPhysicalDevice phys, uint32_t type_bits,
                            VkMemoryPropertyFlags want) {
    VkPhysicalDeviceMemoryProperties mp;
    vkGetPhysicalDeviceMemoryProperties(phys, &mp);
    for (uint32_t i = 0; i < mp.memoryTypeCount; i++) {
        if ((type_bits & (1u << i)) &&
            (mp.memoryTypes[i].propertyFlags & want) == want)
            return i;
    }
    return UINT32_MAX;
}

static const char *device_type_name(VkPhysicalDeviceType t) {
    switch (t) {
    case VK_PHYSICAL_DEVICE_TYPE_CPU: return "CPU";
    case VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU: return "DISCRETE_GPU";
    case VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU: return "INTEGRATED_GPU";
    case VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU: return "VIRTUAL_GPU";
    default: return "OTHER";
    }
}

int main(int argc, char **argv) {
    if (argc < 6) {
        fprintf(stderr,
            "usage: gpu_vk_graphics VERT.spv FRAG.spv W H OUT.rgba "
            "[--push PUSH.bin] [--entry-vertex NAME] "
            "[--entry-fragment NAME]\n");
        return 2;
    }
    const char *vert_path = argv[1], *frag_path = argv[2];
    long w_long = strtol(argv[3], NULL, 10);
    long h_long = strtol(argv[4], NULL, 10);
    const char *out_path = argv[5];
    const char *push_path = NULL;
    const char *entry_vert = "main", *entry_frag = "main";
    for (int i = 6; i < argc; i++) {
        if (!strcmp(argv[i], "--push") && i + 1 < argc) push_path = argv[++i];
        else if (!strcmp(argv[i], "--entry-vertex") && i + 1 < argc)
            entry_vert = argv[++i];
        else if (!strcmp(argv[i], "--entry-fragment") && i + 1 < argc)
            entry_frag = argv[++i];
        else {
            fprintf(stderr, "gpu_vk_graphics: unknown argument %s\n", argv[i]);
            return 2;
        }
    }
    if (w_long <= 0 || h_long <= 0 || w_long > 16384 || h_long > 16384) {
        fprintf(stderr, "gpu_vk_graphics: bad dimensions %ldx%ld\n",
                w_long, h_long);
        return 2;
    }
    uint32_t W = (uint32_t)w_long, H = (uint32_t)h_long;

    size_t vert_len = 0, frag_len = 0, push_len = 0;
    uint8_t *vert_code = read_file(vert_path, &vert_len);
    uint8_t *frag_code = read_file(frag_path, &frag_len);
    uint8_t *push_data = push_path ? read_file(push_path, &push_len) : NULL;
    if (!vert_code || !frag_code || (push_path && !push_data)) {
        fprintf(stderr, "gpu_vk_graphics: cannot read input file\n");
        return 1;
    }
    /* Reject obviously invalid SPIR-V before handing it to the driver:
     * size must be a nonzero multiple of 4 and start with the magic. */
    const uint8_t *codes[2] = {vert_code, frag_code};
    size_t lens[2] = {vert_len, frag_len};
    const char *names[2] = {"vertex", "fragment"};
    for (int i = 0; i < 2; i++) {
        uint32_t magic = 0;
        if (lens[i] >= 4) memcpy(&magic, codes[i], 4);
        if (lens[i] == 0 || lens[i] % 4 != 0 || magic != 0x07230203u) {
            fprintf(stderr,
                    "gpu_vk_graphics: %s shader is not valid SPIR-V "
                    "(size %zu, magic 0x%08x)\n", names[i], lens[i], magic);
            return 1;
        }
    }

    VkResult r;
    g_stage = "vkCreateInstance";
    VkApplicationInfo app = {0};
    app.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.pApplicationName = "gpu_vk_graphics";
    app.apiVersion = VK_API_VERSION_1_1;
    VkInstanceCreateInfo ici = {0};
    ici.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    ici.pApplicationInfo = &app;
    VkInstance inst = VK_NULL_HANDLE;
    r = vkCreateInstance(&ici, NULL, &inst);
    if (r != VK_SUCCESS) return fail(r);

    g_stage = "vkEnumeratePhysicalDevices";
    uint32_t ndev = 0;
    r = vkEnumeratePhysicalDevices(inst, &ndev, NULL);
    if (r != VK_SUCCESS || ndev == 0) return fail(r ? r : VK_ERROR_INITIALIZATION_FAILED);
    VkPhysicalDevice *devs = malloc(sizeof(*devs) * ndev);
    r = vkEnumeratePhysicalDevices(inst, &ndev, devs);
    if (r != VK_SUCCESS) return fail(r);

    /* Prefer a CPU (software) device; fall back to the first device and
     * label it honestly in the output line. */
    VkPhysicalDevice phys = devs[0];
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(phys, &props);
    for (uint32_t i = 0; i < ndev; i++) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(devs[i], &p);
        if (p.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU) {
            phys = devs[i]; props = p; break;
        }
    }
    int is_software = props.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU;
    printf("device_name=%s device_type=%s software_renderer=%s "
           "api_version=%u.%u.%u offscreen_only=yes window=no swapchain=no\n",
           props.deviceName, device_type_name(props.deviceType),
           is_software ? "yes" : "no",
           VK_VERSION_MAJOR(props.apiVersion),
           VK_VERSION_MINOR(props.apiVersion),
           VK_VERSION_PATCH(props.apiVersion));
    fflush(stdout);

    uint32_t push_range = push_len ? (uint32_t)push_len : 4u;
    if (push_range > props.limits.maxPushConstantsSize) {
        fprintf(stderr, "gpu_vk_graphics: push data %u exceeds device "
                "limit %u\n", push_range, props.limits.maxPushConstantsSize);
        return 1;
    }

    g_stage = "find graphics queue family";
    uint32_t nqf = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(phys, &nqf, NULL);
    VkQueueFamilyProperties *qfs = malloc(sizeof(*qfs) * nqf);
    vkGetPhysicalDeviceQueueFamilyProperties(phys, &nqf, qfs);
    uint32_t qfam = UINT32_MAX;
    for (uint32_t i = 0; i < nqf; i++)
        if (qfs[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) { qfam = i; break; }
    if (qfam == UINT32_MAX) return fail(VK_ERROR_INITIALIZATION_FAILED);

    g_stage = "vkCreateDevice";
    float prio = 1.0f;
    VkDeviceQueueCreateInfo qci = {0};
    qci.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
    qci.queueFamilyIndex = qfam;
    qci.queueCount = 1;
    qci.pQueuePriorities = &prio;
    VkDeviceCreateInfo dci = {0};
    dci.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO;
    dci.queueCreateInfoCount = 1;
    dci.pQueueCreateInfos = &qci;
    VkDevice dev = VK_NULL_HANDLE;
    r = vkCreateDevice(phys, &dci, NULL, &dev);
    if (r != VK_SUCCESS) return fail(r);
    VkQueue queue;
    vkGetDeviceQueue(dev, qfam, 0, &queue);

    /* Shader modules. */
    g_stage = "vkCreateShaderModule(vertex)";
    VkShaderModuleCreateInfo smi = {0};
    smi.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
    smi.codeSize = vert_len;
    smi.pCode = (const uint32_t *)vert_code;
    VkShaderModule vert_mod;
    r = vkCreateShaderModule(dev, &smi, NULL, &vert_mod);
    if (r != VK_SUCCESS) return fail(r);
    g_stage = "vkCreateShaderModule(fragment)";
    smi.codeSize = frag_len;
    smi.pCode = (const uint32_t *)frag_code;
    VkShaderModule frag_mod;
    r = vkCreateShaderModule(dev, &smi, NULL, &frag_mod);
    if (r != VK_SUCCESS) return fail(r);

    /* Offscreen RGBA8 image. */
    g_stage = "vkCreateImage";
    VkImageCreateInfo imci = {0};
    imci.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO;
    imci.imageType = VK_IMAGE_TYPE_2D;
    imci.format = VK_FORMAT_R8G8B8A8_UNORM;
    imci.extent.width = W; imci.extent.height = H; imci.extent.depth = 1;
    imci.mipLevels = 1; imci.arrayLayers = 1;
    imci.samples = VK_SAMPLE_COUNT_1_BIT;
    imci.tiling = VK_IMAGE_TILING_OPTIMAL;
    imci.usage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT |
                 VK_IMAGE_USAGE_TRANSFER_SRC_BIT;
    imci.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    VkImage image;
    r = vkCreateImage(dev, &imci, NULL, &image);
    if (r != VK_SUCCESS) return fail(r);
    VkMemoryRequirements mreq;
    vkGetImageMemoryRequirements(dev, image, &mreq);
    g_stage = "vkAllocateMemory(image)";
    VkMemoryAllocateInfo mai = {0};
    mai.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
    mai.allocationSize = mreq.size;
    mai.memoryTypeIndex = find_memory(phys, mreq.memoryTypeBits,
                                      VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    if (mai.memoryTypeIndex == UINT32_MAX)
        mai.memoryTypeIndex = find_memory(phys, mreq.memoryTypeBits, 0);
    if (mai.memoryTypeIndex == UINT32_MAX)
        return fail(VK_ERROR_OUT_OF_DEVICE_MEMORY);
    VkDeviceMemory image_mem;
    r = vkAllocateMemory(dev, &mai, NULL, &image_mem);
    if (r != VK_SUCCESS) return fail(r);
    vkBindImageMemory(dev, image, image_mem, 0);

    g_stage = "vkCreateImageView";
    VkImageViewCreateInfo ivci = {0};
    ivci.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO;
    ivci.image = image;
    ivci.viewType = VK_IMAGE_VIEW_TYPE_2D;
    ivci.format = VK_FORMAT_R8G8B8A8_UNORM;
    ivci.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    ivci.subresourceRange.levelCount = 1;
    ivci.subresourceRange.layerCount = 1;
    VkImageView view;
    r = vkCreateImageView(dev, &ivci, NULL, &view);
    if (r != VK_SUCCESS) return fail(r);

    /* Host-visible staging buffer for readback. */
    VkDeviceSize buf_size = (VkDeviceSize)W * H * 4;
    g_stage = "vkCreateBuffer(readback)";
    VkBufferCreateInfo bci = {0};
    bci.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO;
    bci.size = buf_size;
    bci.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    VkBuffer buf;
    r = vkCreateBuffer(dev, &bci, NULL, &buf);
    if (r != VK_SUCCESS) return fail(r);
    vkGetBufferMemoryRequirements(dev, buf, &mreq);
    mai.allocationSize = mreq.size;
    mai.memoryTypeIndex = find_memory(phys, mreq.memoryTypeBits,
        VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
        VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    if (mai.memoryTypeIndex == UINT32_MAX)
        return fail(VK_ERROR_OUT_OF_DEVICE_MEMORY);
    g_stage = "vkAllocateMemory(readback)";
    VkDeviceMemory buf_mem;
    r = vkAllocateMemory(dev, &mai, NULL, &buf_mem);
    if (r != VK_SUCCESS) return fail(r);
    vkBindBufferMemory(dev, buf, buf_mem, 0);

    /* Render pass: clear, draw, leave in TRANSFER_SRC layout. */
    g_stage = "vkCreateRenderPass";
    VkAttachmentDescription att = {0};
    att.format = VK_FORMAT_R8G8B8A8_UNORM;
    att.samples = VK_SAMPLE_COUNT_1_BIT;
    att.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    att.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    att.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    att.stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    att.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    att.finalLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
    VkAttachmentReference att_ref = {0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sub = {0};
    sub.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
    sub.colorAttachmentCount = 1;
    sub.pColorAttachments = &att_ref;
    VkSubpassDependency dep = {0};
    dep.srcSubpass = 0;
    dep.dstSubpass = VK_SUBPASS_EXTERNAL;
    dep.srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    dep.dstStageMask = VK_PIPELINE_STAGE_TRANSFER_BIT;
    dep.srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT;
    dep.dstAccessMask = VK_ACCESS_TRANSFER_READ_BIT;
    VkRenderPassCreateInfo rpci = {0};
    rpci.sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO;
    rpci.attachmentCount = 1; rpci.pAttachments = &att;
    rpci.subpassCount = 1; rpci.pSubpasses = &sub;
    rpci.dependencyCount = 1; rpci.pDependencies = &dep;
    VkRenderPass rp;
    r = vkCreateRenderPass(dev, &rpci, NULL, &rp);
    if (r != VK_SUCCESS) return fail(r);

    g_stage = "vkCreateFramebuffer";
    VkFramebufferCreateInfo fbci = {0};
    fbci.sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO;
    fbci.renderPass = rp;
    fbci.attachmentCount = 1; fbci.pAttachments = &view;
    fbci.width = W; fbci.height = H; fbci.layers = 1;
    VkFramebuffer fb;
    r = vkCreateFramebuffer(dev, &fbci, NULL, &fb);
    if (r != VK_SUCCESS) return fail(r);

    /* Pipeline layout with one push-constant range for both stages. */
    g_stage = "vkCreatePipelineLayout";
    VkPushConstantRange pcr = {0};
    pcr.stageFlags = VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT;
    pcr.offset = 0;
    pcr.size = push_range;
    VkPipelineLayoutCreateInfo plci = {0};
    plci.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    plci.pushConstantRangeCount = 1;
    plci.pPushConstantRanges = &pcr;
    VkPipelineLayout layout;
    r = vkCreatePipelineLayout(dev, &plci, NULL, &layout);
    if (r != VK_SUCCESS) return fail(r);

    g_stage = "vkCreateGraphicsPipelines";
    VkPipelineShaderStageCreateInfo stages[2] = {{0}, {0}};
    stages[0].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    stages[0].module = vert_mod;
    stages[0].pName = entry_vert;
    stages[1].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stages[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    stages[1].module = frag_mod;
    stages[1].pName = entry_frag;
    VkPipelineVertexInputStateCreateInfo vin = {0};
    vin.sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO;
    VkPipelineInputAssemblyStateCreateInfo ia = {0};
    ia.sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO;
    ia.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkViewport vp = {0, 0, (float)W, (float)H, 0.0f, 1.0f};
    VkRect2D scissor = {{0, 0}, {W, H}};
    VkPipelineViewportStateCreateInfo vps = {0};
    vps.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO;
    vps.viewportCount = 1; vps.pViewports = &vp;
    vps.scissorCount = 1; vps.pScissors = &scissor;
    VkPipelineRasterizationStateCreateInfo rs = {0};
    rs.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO;
    rs.polygonMode = VK_POLYGON_MODE_FILL;
    rs.cullMode = VK_CULL_MODE_NONE;
    rs.frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE;
    rs.lineWidth = 1.0f;
    VkPipelineMultisampleStateCreateInfo ms = {0};
    ms.sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO;
    ms.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
    VkPipelineColorBlendAttachmentState blend_att = {0};
    blend_att.colorWriteMask = VK_COLOR_COMPONENT_R_BIT |
        VK_COLOR_COMPONENT_G_BIT | VK_COLOR_COMPONENT_B_BIT |
        VK_COLOR_COMPONENT_A_BIT;
    VkPipelineColorBlendStateCreateInfo blend = {0};
    blend.sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO;
    blend.attachmentCount = 1;
    blend.pAttachments = &blend_att;
    VkGraphicsPipelineCreateInfo gpci = {0};
    gpci.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO;
    gpci.stageCount = 2; gpci.pStages = stages;
    gpci.pVertexInputState = &vin;
    gpci.pInputAssemblyState = &ia;
    gpci.pViewportState = &vps;
    gpci.pRasterizationState = &rs;
    gpci.pMultisampleState = &ms;
    gpci.pColorBlendState = &blend;
    gpci.layout = layout;
    gpci.renderPass = rp;
    VkPipeline pipeline;
    r = vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1, &gpci, NULL,
                                  &pipeline);
    if (r != VK_SUCCESS) return fail(r);

    /* Command buffer: render pass, draw 3 vertices, copy to host. */
    g_stage = "vkCreateCommandPool";
    VkCommandPoolCreateInfo cpci = {0};
    cpci.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO;
    cpci.queueFamilyIndex = qfam;
    VkCommandPool pool;
    r = vkCreateCommandPool(dev, &cpci, NULL, &pool);
    if (r != VK_SUCCESS) return fail(r);
    VkCommandBufferAllocateInfo cbai = {0};
    cbai.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO;
    cbai.commandPool = pool;
    cbai.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    cbai.commandBufferCount = 1;
    VkCommandBuffer cmd;
    r = vkAllocateCommandBuffers(dev, &cbai, &cmd);
    if (r != VK_SUCCESS) return fail(r);
    VkCommandBufferBeginInfo cbbi = {0};
    cbbi.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO;
    cbbi.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    r = vkBeginCommandBuffer(cmd, &cbbi);
    if (r != VK_SUCCESS) return fail(r);

    VkClearValue clear;
    clear.color.float32[0] = 0.0f; clear.color.float32[1] = 0.0f;
    clear.color.float32[2] = 0.0f; clear.color.float32[3] = 1.0f;
    VkRenderPassBeginInfo rpbi = {0};
    rpbi.sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO;
    rpbi.renderPass = rp;
    rpbi.framebuffer = fb;
    rpbi.renderArea.extent.width = W;
    rpbi.renderArea.extent.height = H;
    rpbi.clearValueCount = 1;
    rpbi.pClearValues = &clear;
    vkCmdBeginRenderPass(cmd, &rpbi, VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline);
    if (push_data)
        vkCmdPushConstants(cmd, layout,
            VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT,
            0, (uint32_t)push_len, push_data);
    vkCmdDraw(cmd, 3, 1, 0, 0);
    vkCmdEndRenderPass(cmd);

    VkBufferImageCopy region = {0};
    region.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    region.imageSubresource.layerCount = 1;
    region.imageExtent.width = W;
    region.imageExtent.height = H;
    region.imageExtent.depth = 1;
    vkCmdCopyImageToBuffer(cmd, image,
                           VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                           buf, 1, &region);
    r = vkEndCommandBuffer(cmd);
    if (r != VK_SUCCESS) return fail(r);

    g_stage = "vkQueueSubmit";
    VkSubmitInfo si = {0};
    si.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO;
    si.commandBufferCount = 1;
    si.pCommandBuffers = &cmd;
    VkFenceCreateInfo fci = {0};
    fci.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO;
    VkFence fence;
    r = vkCreateFence(dev, &fci, NULL, &fence);
    if (r != VK_SUCCESS) return fail(r);
    r = vkQueueSubmit(queue, 1, &si, fence);
    if (r != VK_SUCCESS) return fail(r);
    g_stage = "vkWaitForFences";
    r = vkWaitForFences(dev, 1, &fence, VK_TRUE, UINT64_MAX);
    if (r != VK_SUCCESS) return fail(r);

    g_stage = "vkMapMemory(readback)";
    void *mapped = NULL;
    r = vkMapMemory(dev, buf_mem, 0, buf_size, 0, &mapped);
    if (r != VK_SUCCESS) return fail(r);
    FILE *out = fopen(out_path, "wb");
    if (!out) {
        fprintf(stderr, "gpu_vk_graphics: cannot open output %s\n", out_path);
        return 1;
    }
    size_t wrote = fwrite(mapped, 1, (size_t)buf_size, out);
    fclose(out);
    vkUnmapMemory(dev, buf_mem);
    if (wrote != (size_t)buf_size) {
        fprintf(stderr, "gpu_vk_graphics: short write to %s\n", out_path);
        return 1;
    }
    printf("wrote %s %ux%u RGBA8 raw %zu bytes\n", out_path, W, H,
           (size_t)buf_size);
    /* Process exit reclaims Vulkan objects; no timing is reported. */
    return 0;
}
