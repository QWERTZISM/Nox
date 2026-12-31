// SPDX-License-Identifier: MIT
/*
 * shim.c - kernel glue for the nixdrv device. Glue only.
 *
 * All device policy and state live in driver.nx (compiled to
 * driver_nx.o, exported as nx_nixdrv_*): buffer contents, length,
 * exclusive open, checksum, transform, counters and every error
 * decision. This file only does what Nox cannot express against
 * the kernel ABI: register a miscdevice and a /proc entry, take a
 * mutex around every Nox call (the Nox state is a single global
 * instance and is not reentrant), copy bytes between userspace
 * and the Nox byte-at-a-time API through a small staging buffer,
 * and translate the ioctl request number. The only decisions made
 * here are user-copy safety (bounds against the file position and
 * the staging buffer, -EFAULT on a bad user pointer) and locking;
 * anything that looks like policy - capacity capping, exclusive
 * open, error codes, counters - is decided by the Nox calls.
 *
 * The staging buffer is sized to the device capacity as reported
 * by the Nox side at build time of this file (128); the accepted
 * count always comes from nx_nixdrv_write_begin(), and the shim
 * never stages more than that count, so a capacity change in
 * driver.nx beyond the staging size would need this buffer grown
 * to match (the read path likewise clamps to the staging size).
 */
#include <linux/errno.h>
#include <linux/fs.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/uaccess.h>

#include "nixdrv_uapi.h"

/* Device policy/state, implemented in driver.nx. */
extern void nx_nixdrv_reset(void);
extern int nx_nixdrv_open(void);
extern void nx_nixdrv_close(void);
extern int nx_nixdrv_capacity(void);
extern int nx_nixdrv_length(void);
extern int nx_nixdrv_write_begin(int count);
extern int nx_nixdrv_write_byte(int index, int byte);
extern int nx_nixdrv_write_commit(void);
extern int nx_nixdrv_read_byte(int index);
extern void nx_nixdrv_read_commit(int count);
extern long long nx_nixdrv_ioctl(int cmd, long long arg);
extern long long nx_nixdrv_stats(int index);

/* Defined below: strong override of the Nox object's weak default. */
extern void nix_panic_handler(const void *reason, const void *file,
			      long long line, long long col,
			      const void *func, const void *msg);

/* Staging for user copies; see the capacity note above. */
#define NIXDRV_STAGE_SIZE 128

/* Serialises every call into the Nox state. */
static DEFINE_MUTEX(nixdrv_lock);

/*
 * Strong override of the weak default panic handler emitted with
 * the freestanding Nox object. The arguments are opaque here (the
 * Nox side passes reason/file/line/col/function/message); only
 * the numeric line/col are printed, the pointers are never
 * dereferenced. A Nox panic in kernel context is unrecoverable,
 * so this prints and panics rather than returning into code whose
 * invariants have already been violated.
 */
void nix_panic_handler(const void *reason, const void *file,
		       long long line, long long col,
		       const void *func, const void *msg)
{
	(void)reason;
	(void)file;
	(void)func;
	(void)msg;
	pr_emerg("nixdrv: Nox panic at line %lld col %lld\n", line, col);
	panic("nixdrv: unrecoverable Nox panic (line %lld col %lld)\n",
	      line, col);
}

static int nixdrv_open(struct inode *inode, struct file *file)
{
	int ret;

	mutex_lock(&nixdrv_lock);
	ret = nx_nixdrv_open();
	mutex_unlock(&nixdrv_lock);
	return ret;
}

static int nixdrv_release(struct inode *inode, struct file *file)
{
	mutex_lock(&nixdrv_lock);
	nx_nixdrv_close();
	mutex_unlock(&nixdrv_lock);
	return 0;
}

static ssize_t nixdrv_read(struct file *file, char __user *buf,
			   size_t count, loff_t *ppos)
{
	unsigned char stage[NIXDRV_STAGE_SIZE];
	int len, n, i;

	if (count == 0)
		return 0;

	mutex_lock(&nixdrv_lock);
	len = nx_nixdrv_length();
	if (*ppos < 0) {
		mutex_unlock(&nixdrv_lock);
		return -EINVAL;
	}
	if (*ppos >= len) {
		mutex_unlock(&nixdrv_lock);
		return 0;
	}
	/* min(count, len - pos), also bounded by the staging buffer. */
	n = len - (int)*ppos;
	if (n > (int)count)
		n = (int)count;
	if (n > NIXDRV_STAGE_SIZE)
		n = NIXDRV_STAGE_SIZE;
	for (i = 0; i < n; i++) {
		int byte = nx_nixdrv_read_byte((int)*ppos + i);

		if (byte < 0) { /* cannot happen: bounds checked above */
			mutex_unlock(&nixdrv_lock);
			return byte;
		}
		stage[i] = (unsigned char)byte;
	}
	if (copy_to_user(buf, stage, n)) {
		mutex_unlock(&nixdrv_lock);
		return -EFAULT;
	}
	nx_nixdrv_read_commit(n);
	*ppos += n;
	mutex_unlock(&nixdrv_lock);
	return n;
}

static ssize_t nixdrv_write(struct file *file, const char __user *buf,
			    size_t count, loff_t *ppos)
{
	unsigned char stage[NIXDRV_STAGE_SIZE];
	int request, accepted, i, ret;

	/*
	 * A write replaces the whole content from offset 0 whatever
	 * the current position is. The Nox side decides how many
	 * bytes are accepted (capped at capacity); the shim only
	 * bounds the request it passes in so it fits an int and the
	 * staging buffer.
	 */
	request = count > NIXDRV_STAGE_SIZE ? NIXDRV_STAGE_SIZE : (int)count;

	mutex_lock(&nixdrv_lock);
	accepted = nx_nixdrv_write_begin(request);
	if (accepted < 0) {
		mutex_unlock(&nixdrv_lock);
		return accepted;
	}
	if (accepted > NIXDRV_STAGE_SIZE)
		accepted = NIXDRV_STAGE_SIZE;
	/*
	 * Stage the user bytes before feeding any of them to the
	 * Nox side, so a bad user pointer (-EFAULT) leaves the old
	 * content and length completely untouched.
	 */
	if (accepted > 0 && copy_from_user(stage, buf, accepted)) {
		mutex_unlock(&nixdrv_lock);
		return -EFAULT;
	}
	for (i = 0; i < accepted; i++) {
		ret = nx_nixdrv_write_byte(i, stage[i]);
		if (ret < 0) { /* cannot happen: begin accepted these */
			mutex_unlock(&nixdrv_lock);
			return ret;
		}
	}
	ret = nx_nixdrv_write_commit();
	mutex_unlock(&nixdrv_lock);
	if (ret < 0)
		return ret;
	*ppos = accepted;
	return accepted;
}

static loff_t nixdrv_llseek(struct file *file, loff_t offset, int whence)
{
	loff_t base, newpos;
	int len;

	mutex_lock(&nixdrv_lock);
	len = nx_nixdrv_length();
	switch (whence) {
	case SEEK_SET:
		base = 0;
		break;
	case SEEK_CUR:
		base = file->f_pos;
		break;
	case SEEK_END:
		base = len;
		break;
	default:
		mutex_unlock(&nixdrv_lock);
		return -EINVAL;
	}
	/*
	 * Clamp to 0..len. The comparisons against len first keep
	 * base + offset from overflowing for extreme offsets:
	 * base is in 0..len, so offset > len always clamps high
	 * and offset < -len always clamps low.
	 */
	if (offset > len)
		newpos = len;
	else if (offset < -len)
		newpos = 0;
	else
		newpos = base + offset;
	if (newpos < 0)
		newpos = 0;
	if (newpos > len)
		newpos = len;
	file->f_pos = newpos;
	mutex_unlock(&nixdrv_lock);
	return newpos;
}

static long nixdrv_ioctl(struct file *file, unsigned int cmd,
			 unsigned long arg)
{
	long long ret;

	if (_IOC_TYPE(cmd) != NIXDRV_IOC_MAGIC)
		return -ENOTTY;
	/*
	 * The argument travels by value in the arg slot itself (see
	 * nixdrv_uapi.h); it is not a user pointer. The Nox side
	 * validates the command number and the value and returns
	 * the result, negative for an errno (unknown cmd is -25,
	 * i.e. -ENOTTY).
	 */
	mutex_lock(&nixdrv_lock);
	ret = nx_nixdrv_ioctl((int)_IOC_NR(cmd), (long long)arg);
	mutex_unlock(&nixdrv_lock);
	return (long)ret;
}

static const struct file_operations nixdrv_fops = {
	.owner		= THIS_MODULE,
	.open		= nixdrv_open,
	.release	= nixdrv_release,
	.read		= nixdrv_read,
	.write		= nixdrv_write,
	.llseek		= nixdrv_llseek,
	.unlocked_ioctl	= nixdrv_ioctl,
};

static struct miscdevice nixdrv_misc = {
	.minor	= MISC_DYNAMIC_MINOR,
	.name	= "nixdrv",
	.fops	= &nixdrv_fops,
	/*
	 * Demo device: world-accessible so an unprivileged test can
	 * open it; the exclusive-open policy in the Nox code still
	 * serialises users. Tighten this for anything real.
	 */
	.mode	= 0666,
};

static int nixdrv_proc_show(struct seq_file *m, void *v)
{
	int len, capacity;
	long long opens, closes, writes, reads, ioctls, errors;

	mutex_lock(&nixdrv_lock);
	len = nx_nixdrv_length();
	capacity = nx_nixdrv_capacity();
	opens = nx_nixdrv_stats(0);
	closes = nx_nixdrv_stats(1);
	writes = nx_nixdrv_stats(2);
	reads = nx_nixdrv_stats(3);
	ioctls = nx_nixdrv_stats(4);
	errors = nx_nixdrv_stats(5);
	mutex_unlock(&nixdrv_lock);

	seq_printf(m, "nixdrv: length=%d capacity=%d\n", len, capacity);
	seq_printf(m, "opens=%lld closes=%lld writes=%lld reads=%lld "
		      "ioctls=%lld errors=%lld\n",
		   opens, closes, writes, reads, ioctls, errors);
	return 0;
}

static int nixdrv_proc_open(struct inode *inode, struct file *file)
{
	return single_open(file, nixdrv_proc_show, NULL);
}

static const struct proc_ops nixdrv_proc_ops = {
	.proc_open	= nixdrv_proc_open,
	.proc_read	= seq_read,
	.proc_lseek	= seq_lseek,
	.proc_release	= single_release,
};

static struct proc_dir_entry *nixdrv_proc_entry;

static int __init nixdrv_init(void)
{
	int ret, capacity;

	mutex_lock(&nixdrv_lock);
	nx_nixdrv_reset();
	capacity = nx_nixdrv_capacity();
	mutex_unlock(&nixdrv_lock);

	ret = misc_register(&nixdrv_misc);
	if (ret) {
		pr_err("nixdrv: misc_register failed: %d\n", ret);
		return ret;
	}
	nixdrv_proc_entry = proc_create("nixdrv", 0444, NULL,
					&nixdrv_proc_ops);
	if (!nixdrv_proc_entry) {
		pr_err("nixdrv: proc_create failed\n");
		misc_deregister(&nixdrv_misc);
		return -ENOMEM;
	}
	pr_info("nixdrv: loaded, /dev/nixdrv minor %d, capacity %d\n",
		nixdrv_misc.minor, capacity);
	return 0;
}

static void __exit nixdrv_exit(void)
{
	proc_remove(nixdrv_proc_entry);
	misc_deregister(&nixdrv_misc);
	pr_info("nixdrv: unloaded\n");
}

module_init(nixdrv_init);
module_exit(nixdrv_exit);

MODULE_LICENSE("GPL");
MODULE_AUTHOR("Nox");
MODULE_DESCRIPTION("nixdrv: 128-byte exclusive-open buffer device, "
		   "policy in Nox (driver.nx), C kernel glue (shim.c)");
