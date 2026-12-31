/* gpu_vk_compute.c -- minimal Vulkan compute runner (Item 21, group B).
 *
 * CORRECTNESS ONLY. This program prints no timing and makes no speed,
 * occupancy, transfer, vendor, or CUDA claims. The intended device in
 * this project is a software renderer (Mesa lavapipe / llvmpipe); the
 * exact device name and type reported by the driver are printed on
 * every run so results are never mislabelled as hardware GPU results.
 *
 * CLI contract:
 *   gpu_vk_compute KERNEL.spv ENTRY WORKGROUPS_X IN0.bin [IN1.bin ...]
 *                  --out OUT.bin --out-size BYTES
 *                  [--push PUSH.bin] [--out-binding N|last]
 *
 * Buffer / binding contract (descriptor set 0, all STORAGE_BUFFER):
 *   - Positional IN files become bindings 0..n-1 in argument order and
 *     are uploaded verbatim.
 *   - By default the output is a NEW zero-initialised buffer at binding
 *     n (one past the last input), sized --out-size bytes, read back to
 *     --out.  Example: a 3-buffer saxpy (x, y, out) is run as
 *         gpu_vk_compute saxpy.spv main 4 x.bin y.bin \
 *             --out out.bin --out-size 4096
 *   - With --out-binding N (or "last"), the output is the existing
 *     input buffer at binding N instead (in-place kernels, e.g. a
 *     2-buffer saxpy where y at binding 1 is overwritten):
 *         gpu_vk_compute saxpy.spv main 4 x.bin y.bin \
 *             --out out.bin --out-size 4096 --out-binding last
 *     In that mode the buffer is sized max(input size, --out-size) and
 *     --out-size bytes are read back.
 *   - WORKGROUPS_X is a positive integer; "X,Y,Z" is also accepted.
 *   - --push PUSH.bin supplies push constants (compute stage, offset 0)
 *     verbatim from the file. Omit it for kernels without push constants.
 *
 * Exit status is nonzero on any usage, file, or Vulkan error.
 * Headers: <vulkan/vulkan.h> (system, or user-local extracted
 * libvulkan-dev via -I). Link: -l:libvulkan.so.1 (system loader) or
 * -lvulkan where the dev symlink exists.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <vulkan/vulkan.h>

static const char *g_prog = "gpu_vk_compute";

static void usage(void) {
    fprintf(stderr,
        "usage: %s KERNEL.spv ENTRY WORKGROUPS_X IN0.bin [IN1.bin ...]\n"
        "           --out OUT.bin --out-size BYTES\n"
        "           [--push PUSH.bin] [--out-binding N|last]\n"
        "  inputs -> storage-buffer bindings 0..n-1 (set 0), in order\n"
        "  default output: new buffer at binding n, --out-size bytes\n"
        "  --out-binding N|last: output is existing input buffer N (in-place)\n",
        g_prog);
}

static int fail(const char *what, VkResult r) {
    fprintf(stderr, "gpu_vk_compute: error: %s (VkResult %d)\n", what, (int)r);
    return 1;
}

/* Read a whole file. Returns malloc'd buffer (at least 1 byte) or NULL. */
static unsigned char *read_file(const char *path, size_t *out_len) {
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); return NULL; }
    if (fseek(f, 0, SEEK_END) != 0) { perror(path); fclose(f); return NULL; }
    long n = ftell(f);
    if (n < 0) { perror(path); fclose(f); return NULL; }
    if (fseek(f, 0, SEEK_SET) != 0) { perror(path); fclose(f); return NULL; }
    unsigned char *buf = (unsigned char *)malloc(n > 0 ? (size_t)n : 1);
    if (!buf) { fclose(f); return NULL; }
    if (n > 0 && fread(buf, 1, (size_t)n, f) != (size_t)n) {
        fprintf(stderr, "gpu_vk_compute: error: short read on %s\n", path);
        free(buf); fclose(f); return NULL;
    }
    fclose(f);
    *out_len = (size_t)n;
    return buf;
}

static const char *device_type_name(VkPhysicalDeviceType t) {
    switch (t) {
    case VK_PHYSICAL_DEVICE_TYPE_CPU: return "CPU (software)";
    case VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU: return "INTEGRATED_GPU";
    case VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU: return "DISCRETE_GPU";
    case VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU: return "VIRTUAL_GPU";
    default: return "OTHER";
    }
}

typedef struct {
    VkBuffer buffer;
    VkDeviceMemory memory;
    VkDeviceSize size;
    void *mapped;
} Buffer;

static uint32_t find_memory_type(VkPhysicalDevice phys, uint32_t type_bits,
                                 VkMemoryPropertyFlags want) {
    VkPhysicalDeviceMemoryProperties props;
    vkGetPhysicalDeviceMemoryProperties(phys, &props);
    for (uint32_t i = 0; i < props.memoryTypeCount; i++) {
        if ((type_bits & (1u << i)) &&
            (props.memoryTypes[i].propertyFlags & want) == want)
            return i;
    }
    return UINT32_MAX;
}

static VkResult create_buffer(VkDevice dev, VkPhysicalDevice phys,
                              VkDeviceSize size, Buffer *out) {
    memset(out, 0, sizeof(*out));
    out->size = size > 0 ? size : 4;
    VkBufferCreateInfo bci = {0};
    bci.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO;
    bci.size = out->size;
    bci.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
    bci.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
    VkResult r = vkCreateBuffer(dev, &bci, NULL, &out->buffer);
    if (r != VK_SUCCESS) return r;
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(dev, out->buffer, &req);
    uint32_t mt = find_memory_type(phys, req.memoryTypeBits,
        VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
        VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    if (mt == UINT32_MAX) return VK_ERROR_FEATURE_NOT_PRESENT;
    VkMemoryAllocateInfo mai = {0};
    mai.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
    mai.allocationSize = req.size;
    mai.memoryTypeIndex = mt;
    r = vkAllocateMemory(dev, &mai, NULL, &out->memory);
    if (r != VK_SUCCESS) return r;
    r = vkBindBufferMemory(dev, out->buffer, out->memory, 0);
    if (r != VK_SUCCESS) return r;
    r = vkMapMemory(dev, out->memory, 0, out->size, 0, &out->mapped);
    if (r != VK_SUCCESS) return r;
    memset(out->mapped, 0, (size_t)out->size);
    return VK_SUCCESS;
}

int main(int argc, char **argv) {
    g_prog = argv[0];
    if (argc >= 2 && (strcmp(argv[1], "--help") == 0 ||
                      strcmp(argv[1], "-h") == 0)) {
        usage();
        return 0;
    }
    if (argc < 4) { usage(); return 2; }
    const char *spv_path = argv[1];
    const char *entry = argv[2];
    uint32_t wg[3] = {0, 1, 1};
    {
        char *end = NULL;
        long x = strtol(argv[3], &end, 10);
        if (end == argv[3] || x <= 0) {
            fprintf(stderr, "gpu_vk_compute: error: bad WORKGROUPS_X '%s'\n",
                    argv[3]);
            return 2;
        }
        wg[0] = (uint32_t)x;
        if (*end == ',') {
            long y = strtol(end + 1, &end, 10);
            if (y <= 0) { usage(); return 2; }
            wg[1] = (uint32_t)y;
            if (*end == ',') {
                long z = strtol(end + 1, &end, 10);
                if (z <= 0) { usage(); return 2; }
                wg[2] = (uint32_t)z;
            }
        }
        if (*end != '\0') { usage(); return 2; }
    }

    const char *inputs[64];
    int n_inputs = 0;
    const char *out_path = NULL;
    long out_size = -1;
    const char *push_path = NULL;
    long out_binding = -1; /* -1 = new buffer at binding n_inputs */
    int out_binding_last = 0;

    for (int i = 4; i < argc; i++) {
        if (strcmp(argv[i], "--out") == 0 && i + 1 < argc) {
            out_path = argv[++i];
        } else if (strcmp(argv[i], "--out-size") == 0 && i + 1 < argc) {
            char *end = NULL;
            out_size = strtol(argv[++i], &end, 10);
            if (*end != '\0' || out_size <= 0) {
                fprintf(stderr, "gpu_vk_compute: error: bad --out-size\n");
                return 2;
            }
        } else if (strcmp(argv[i], "--push") == 0 && i + 1 < argc) {
            push_path = argv[++i];
        } else if (strcmp(argv[i], "--out-binding") == 0 && i + 1 < argc) {
            const char *v = argv[++i];
            if (strcmp(v, "last") == 0) {
                out_binding_last = 1;
            } else {
                char *end = NULL;
                out_binding = strtol(v, &end, 10);
                if (*end != '\0' || out_binding < 0) {
                    fprintf(stderr,
                            "gpu_vk_compute: error: bad --out-binding\n");
                    return 2;
                }
            }
        } else if (argv[i][0] == '-' && argv[i][1] == '-') {
            fprintf(stderr, "gpu_vk_compute: error: unknown option %s\n",
                    argv[i]);
            usage();
            return 2;
        } else {
            if (n_inputs >= 64) {
                fprintf(stderr, "gpu_vk_compute: error: too many inputs\n");
                return 2;
            }
            inputs[n_inputs++] = argv[i];
        }
    }
    if (!out_path || out_size <= 0) {
        fprintf(stderr,
                "gpu_vk_compute: error: --out and --out-size are required\n");
        usage();
        return 2;
    }
    if (out_binding_last) {
        if (n_inputs == 0) {
            fprintf(stderr, "gpu_vk_compute: error: --out-binding last "
                            "needs at least one input\n");
            return 2;
        }
        out_binding = n_inputs - 1;
    }
    if (out_binding >= n_inputs && out_binding != -1) {
        fprintf(stderr, "gpu_vk_compute: error: --out-binding %ld out of "
                        "range for %d inputs\n", out_binding, n_inputs);
        return 2;
    }
    int n_buffers = (out_binding == -1) ? n_inputs + 1 : n_inputs;
    int out_index = (out_binding == -1) ? n_inputs : (int)out_binding;

    size_t spv_len = 0;
    unsigned char *spv = read_file(spv_path, &spv_len);
    if (!spv) return 1;
    if (spv_len == 0 || (spv_len % 4) != 0) {
        fprintf(stderr, "gpu_vk_compute: error: %s is not a SPIR-V module "
                        "(size %zu, must be a nonzero multiple of 4)\n",
                spv_path, spv_len);
        return 1;
    }
    uint32_t magic;
    memcpy(&magic, spv, 4);
    if (magic != 0x07230203u) {
        fprintf(stderr, "gpu_vk_compute: error: %s has bad SPIR-V magic "
                        "0x%08x\n", spv_path, magic);
        return 1;
    }

    unsigned char *push = NULL;
    size_t push_len = 0;
    if (push_path) {
        push = read_file(push_path, &push_len);
        if (!push) return 1;
        if (push_len == 0 || (push_len % 4) != 0) {
            fprintf(stderr, "gpu_vk_compute: error: push file size %zu "
                            "must be a nonzero multiple of 4\n", push_len);
            return 1;
        }
    }

    unsigned char *in_data[64];
    size_t in_len[64];
    for (int i = 0; i < n_inputs; i++) {
        in_data[i] = read_file(inputs[i], &in_len[i]);
        if (!in_data[i]) return 1;
        if (in_len[i] == 0) {
            fprintf(stderr, "gpu_vk_compute: error: input %s is empty\n",
                    inputs[i]);
            return 1;
        }
    }

    VkApplicationInfo app = {0};
    app.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.pApplicationName = "gpu_vk_compute";
    app.apiVersion = VK_API_VERSION_1_1;
    VkInstanceCreateInfo ici = {0};
    ici.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    ici.pApplicationInfo = &app;
    VkInstance inst = VK_NULL_HANDLE;
    VkResult r = vkCreateInstance(&ici, NULL, &inst);
    if (r != VK_SUCCESS) return fail("vkCreateInstance", r);

    uint32_t n_dev = 0;
    r = vkEnumeratePhysicalDevices(inst, &n_dev, NULL);
    if (r != VK_SUCCESS || n_dev == 0) {
        fprintf(stderr, "gpu_vk_compute: error: no Vulkan physical "
                        "devices (VkResult %d, count %u)\n", (int)r, n_dev);
        return 1;
    }
    VkPhysicalDevice *devs =
        (VkPhysicalDevice *)malloc(sizeof(VkPhysicalDevice) * n_dev);
    r = vkEnumeratePhysicalDevices(inst, &n_dev, devs);
    if (r != VK_SUCCESS) return fail("vkEnumeratePhysicalDevices", r);

    /* Prefer a CPU (software) device so correctness runs are labelled
     * and executed as software rendering; fall back to the first
     * compute-capable device and label its real type. */
    VkPhysicalDevice phys = VK_NULL_HANDLE;
    uint32_t queue_family = UINT32_MAX;
    VkPhysicalDeviceProperties chosen_props;
    memset(&chosen_props, 0, sizeof(chosen_props));
    for (int pass = 0; pass < 2 && phys == VK_NULL_HANDLE; pass++) {
        for (uint32_t d = 0; d < n_dev; d++) {
            VkPhysicalDeviceProperties props;
            vkGetPhysicalDeviceProperties(devs[d], &props);
            if (pass == 0 &&
                props.deviceType != VK_PHYSICAL_DEVICE_TYPE_CPU)
                continue;
            uint32_t n_qf = 0;
            vkGetPhysicalDeviceQueueFamilyProperties(devs[d], &n_qf, NULL);
            VkQueueFamilyProperties *qfs = (VkQueueFamilyProperties *)
                malloc(sizeof(VkQueueFamilyProperties) * (n_qf ? n_qf : 1));
            vkGetPhysicalDeviceQueueFamilyProperties(devs[d], &n_qf, qfs);
            for (uint32_t q = 0; q < n_qf; q++) {
                if (qfs[q].queueFlags & VK_QUEUE_COMPUTE_BIT) {
                    phys = devs[d];
                    queue_family = q;
                    chosen_props = props;
                    break;
                }
            }
            free(qfs);
            if (phys != VK_NULL_HANDLE) break;
        }
    }
    if (phys == VK_NULL_HANDLE) {
        fprintf(stderr, "gpu_vk_compute: error: no compute-capable "
                        "Vulkan device\n");
        return 1;
    }
    printf("device: %s\n", chosen_props.deviceName);
    printf("device_type: %s\n", device_type_name(chosen_props.deviceType));
    if (chosen_props.deviceType == VK_PHYSICAL_DEVICE_TYPE_CPU)
        printf("renderer: software (CPU device, e.g. lavapipe/llvmpipe); "
               "correctness only, no hardware GPU claim\n");
    fflush(stdout);

    if (push_len > chosen_props.limits.maxPushConstantsSize) {
        fprintf(stderr, "gpu_vk_compute: error: push constants %zu bytes "
                        "exceed device limit %u\n", push_len,
                chosen_props.limits.maxPushConstantsSize);
        return 1;
    }
    if (wg[0] > chosen_props.limits.maxComputeWorkGroupCount[0] ||
        wg[1] > chosen_props.limits.maxComputeWorkGroupCount[1] ||
        wg[2] > chosen_props.limits.maxComputeWorkGroupCount[2]) {
        fprintf(stderr, "gpu_vk_compute: error: workgroup count exceeds "
                        "device limit\n");
        return 1;
    }

    float prio = 1.0f;
    VkDeviceQueueCreateInfo qci = {0};
    qci.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
    qci.queueFamilyIndex = queue_family;
    qci.queueCount = 1;
    qci.pQueuePriorities = &prio;
    VkDeviceCreateInfo dci = {0};
    dci.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO;
    dci.queueCreateInfoCount = 1;
    dci.pQueueCreateInfos = &qci;
    VkDevice dev = VK_NULL_HANDLE;
    r = vkCreateDevice(phys, &dci, NULL, &dev);
    if (r != VK_SUCCESS) return fail("vkCreateDevice", r);
    VkQueue queue = VK_NULL_HANDLE;
    vkGetDeviceQueue(dev, queue_family, 0, &queue);

    Buffer buffers[65];
    memset(buffers, 0, sizeof(buffers));
    for (int i = 0; i < n_buffers; i++) {
        VkDeviceSize sz;
        if (i < n_inputs) {
            sz = in_len[i];
            if (i == out_index && (VkDeviceSize)out_size > sz)
                sz = (VkDeviceSize)out_size;
        } else {
            sz = (VkDeviceSize)out_size;
        }
        r = create_buffer(dev, phys, sz, &buffers[i]);
        if (r != VK_SUCCESS) return fail("create storage buffer", r);
        if (i < n_inputs)
            memcpy(buffers[i].mapped, in_data[i], in_len[i]);
    }

    VkDescriptorSetLayoutBinding bindings[65];
    for (int i = 0; i < n_buffers; i++) {
        memset(&bindings[i], 0, sizeof(bindings[i]));
        bindings[i].binding = (uint32_t)i;
        bindings[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        bindings[i].descriptorCount = 1;
        bindings[i].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
    }
    VkDescriptorSetLayoutCreateInfo dslci = {0};
    dslci.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    dslci.bindingCount = (uint32_t)n_buffers;
    dslci.pBindings = bindings;
    VkDescriptorSetLayout dsl = VK_NULL_HANDLE;
    r = vkCreateDescriptorSetLayout(dev, &dslci, NULL, &dsl);
    if (r != VK_SUCCESS) return fail("vkCreateDescriptorSetLayout", r);

    VkPushConstantRange pcr = {0};
    pcr.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
    pcr.offset = 0;
    pcr.size = (uint32_t)push_len;
    VkPipelineLayoutCreateInfo plci = {0};
    plci.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    plci.setLayoutCount = 1;
    plci.pSetLayouts = &dsl;
    if (push_len > 0) {
        plci.pushConstantRangeCount = 1;
        plci.pPushConstantRanges = &pcr;
    }
    VkPipelineLayout playout = VK_NULL_HANDLE;
    r = vkCreatePipelineLayout(dev, &plci, NULL, &playout);
    if (r != VK_SUCCESS) return fail("vkCreatePipelineLayout", r);

    VkShaderModuleCreateInfo smci = {0};
    smci.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
    smci.codeSize = spv_len;
    smci.pCode = (const uint32_t *)spv;
    VkShaderModule shader = VK_NULL_HANDLE;
    r = vkCreateShaderModule(dev, &smci, NULL, &shader);
    if (r != VK_SUCCESS) return fail("vkCreateShaderModule", r);

    VkPipelineShaderStageCreateInfo stage = {0};
    stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
    stage.module = shader;
    stage.pName = entry;
    VkComputePipelineCreateInfo cpci = {0};
    cpci.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO;
    cpci.stage = stage;
    cpci.layout = playout;
    VkPipeline pipeline = VK_NULL_HANDLE;
    r = vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &cpci, NULL,
                                 &pipeline);
    if (r != VK_SUCCESS) return fail("vkCreateComputePipelines", r);

    VkDescriptorPoolSize pool_size = {0};
    pool_size.type = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
    pool_size.descriptorCount = (uint32_t)n_buffers;
    VkDescriptorPoolCreateInfo dpci = {0};
    dpci.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
    dpci.maxSets = 1;
    dpci.poolSizeCount = 1;
    dpci.pPoolSizes = &pool_size;
    VkDescriptorPool pool = VK_NULL_HANDLE;
    r = vkCreateDescriptorPool(dev, &dpci, NULL, &pool);
    if (r != VK_SUCCESS) return fail("vkCreateDescriptorPool", r);

    VkDescriptorSetAllocateInfo dsai = {0};
    dsai.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
    dsai.descriptorPool = pool;
    dsai.descriptorSetCount = 1;
    dsai.pSetLayouts = &dsl;
    VkDescriptorSet dset = VK_NULL_HANDLE;
    r = vkAllocateDescriptorSets(dev, &dsai, &dset);
    if (r != VK_SUCCESS) return fail("vkAllocateDescriptorSets", r);

    VkDescriptorBufferInfo dbi[65];
    VkWriteDescriptorSet writes[65];
    for (int i = 0; i < n_buffers; i++) {
        memset(&dbi[i], 0, sizeof(dbi[i]));
        dbi[i].buffer = buffers[i].buffer;
        dbi[i].offset = 0;
        dbi[i].range = buffers[i].size;
        memset(&writes[i], 0, sizeof(writes[i]));
        writes[i].sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
        writes[i].dstSet = dset;
        writes[i].dstBinding = (uint32_t)i;
        writes[i].descriptorCount = 1;
        writes[i].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
        writes[i].pBufferInfo = &dbi[i];
    }
    vkUpdateDescriptorSets(dev, (uint32_t)n_buffers, writes, 0, NULL);

    VkCommandPoolCreateInfo cpoolci = {0};
    cpoolci.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO;
    cpoolci.queueFamilyIndex = queue_family;
    VkCommandPool cpool = VK_NULL_HANDLE;
    r = vkCreateCommandPool(dev, &cpoolci, NULL, &cpool);
    if (r != VK_SUCCESS) return fail("vkCreateCommandPool", r);

    VkCommandBufferAllocateInfo cbai = {0};
    cbai.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO;
    cbai.commandPool = cpool;
    cbai.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    cbai.commandBufferCount = 1;
    VkCommandBuffer cmd = VK_NULL_HANDLE;
    r = vkAllocateCommandBuffers(dev, &cbai, &cmd);
    if (r != VK_SUCCESS) return fail("vkAllocateCommandBuffers", r);

    VkCommandBufferBeginInfo cbbi = {0};
    cbbi.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO;
    cbbi.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    r = vkBeginCommandBuffer(cmd, &cbbi);
    if (r != VK_SUCCESS) return fail("vkBeginCommandBuffer", r);
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
    vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, playout,
                            0, 1, &dset, 0, NULL);
    if (push_len > 0)
        vkCmdPushConstants(cmd, playout, VK_SHADER_STAGE_COMPUTE_BIT, 0,
                           (uint32_t)push_len, push);
    vkCmdDispatch(cmd, wg[0], wg[1], wg[2]);
    VkMemoryBarrier barrier = {0};
    barrier.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER;
    barrier.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT;
    barrier.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
    vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                         VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &barrier,
                         0, NULL, 0, NULL);
    r = vkEndCommandBuffer(cmd);
    if (r != VK_SUCCESS) return fail("vkEndCommandBuffer", r);

    VkSubmitInfo submit = {0};
    submit.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO;
    submit.commandBufferCount = 1;
    submit.pCommandBuffers = &cmd;
    VkFenceCreateInfo fci = {0};
    fci.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO;
    VkFence fence = VK_NULL_HANDLE;
    r = vkCreateFence(dev, &fci, NULL, &fence);
    if (r != VK_SUCCESS) return fail("vkCreateFence", r);
    r = vkQueueSubmit(queue, 1, &submit, fence);
    if (r != VK_SUCCESS) return fail("vkQueueSubmit", r);
    r = vkWaitForFences(dev, 1, &fence, VK_TRUE, UINT64_MAX);
    if (r != VK_SUCCESS) return fail("vkWaitForFences", r);

    FILE *of = fopen(out_path, "wb");
    if (!of) { perror(out_path); return 1; }
    if (fwrite(buffers[out_index].mapped, 1, (size_t)out_size, of) !=
        (size_t)out_size) {
        fprintf(stderr, "gpu_vk_compute: error: short write on %s\n",
                out_path);
        fclose(of);
        return 1;
    }
    if (fclose(of) != 0) { perror(out_path); return 1; }

    printf("dispatch: workgroups=%u,%u,%u buffers=%d out_binding=%d "
           "out_bytes=%ld\n", wg[0], wg[1], wg[2], n_buffers,
           out_index, out_size);
    printf("result: ok (correctness run on the device labelled above)\n");

    /* Best-effort teardown; the process exit status already reflects
     * the dispatch result. */
    vkDestroyFence(dev, fence, NULL);
    vkDestroyCommandPool(dev, cpool, NULL);
    vkDestroyDescriptorPool(dev, pool, NULL);
    vkDestroyPipeline(dev, pipeline, NULL);
    vkDestroyShaderModule(dev, shader, NULL);
    vkDestroyPipelineLayout(dev, playout, NULL);
    vkDestroyDescriptorSetLayout(dev, dsl, NULL);
    for (int i = 0; i < n_buffers; i++) {
        if (buffers[i].mapped)
            vkUnmapMemory(dev, buffers[i].memory);
        if (buffers[i].buffer) vkDestroyBuffer(dev, buffers[i].buffer, NULL);
        if (buffers[i].memory) vkFreeMemory(dev, buffers[i].memory, NULL);
    }
    vkDestroyDevice(dev, NULL);
    vkDestroyInstance(inst, NULL);
    free(devs);
    free(spv);
    free(push);
    for (int i = 0; i < n_inputs; i++) free(in_data[i]);
    return 0;
}
