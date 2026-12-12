#include <linux/bio.h>
#include <linux/blk-mq.h>
#include <linux/blkdev.h>
#include <linux/init.h>
#include <linux/module.h>
#include <linux/string.h>
#include <linux/version.h>

#define DEVICE_NAME "zeroblock"

static unsigned int size_mb = 64;
module_param(size_mb, uint, 0444);
MODULE_PARM_DESC(size_mb, "Размер устройства в МиБ, от 1 до 4096");

static int major;
static struct gendisk *zero_disk;
static struct blk_mq_tag_set tag_set;

static blk_status_t zero_request(struct blk_mq_hw_ctx *context,
                                 const struct blk_mq_queue_data *data)
{
    struct request *request = data->rq;
    struct bio *bio;
    blk_status_t status = BLK_STS_OK;

    blk_mq_start_request(request);

    if (req_op(request) != REQ_OP_READ) {
        status = BLK_STS_NOTSUPP;
    } else if (blk_rq_pos(request) > get_capacity(zero_disk) ||
               blk_rq_sectors(request) > get_capacity(zero_disk) - blk_rq_pos(request)) {
        status = BLK_STS_IOERR;
    } else {
        __rq_for_each_bio(bio, request)
            zero_fill_bio(bio);
    }

    blk_mq_end_request(request, status);
    return BLK_STS_OK;
}

static const struct blk_mq_ops queue_operations = {
    .queue_rq = zero_request,
};

static const struct block_device_operations disk_operations = {
    .owner = THIS_MODULE,
};

static int __init zero_init(void)
{
    int result;

    if (size_mb < 1 || size_mb > 4096) {
        pr_err("zeroblock: размер должен быть от 1 до 4096 МиБ\n");
        return -EINVAL;
    }

    major = register_blkdev(0, DEVICE_NAME);
    if (major < 0)
        return major;

    tag_set.ops = &queue_operations;
    tag_set.nr_hw_queues = 1;
    tag_set.queue_depth = 128;
    tag_set.numa_node = NUMA_NO_NODE;

    result = blk_mq_alloc_tag_set(&tag_set);
    if (result)
        goto free_major;

#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 9, 0)
    zero_disk = blk_mq_alloc_disk(&tag_set, NULL, NULL);
#else
    zero_disk = blk_mq_alloc_disk(&tag_set, NULL);
#endif
    if (IS_ERR(zero_disk)) {
        result = PTR_ERR(zero_disk);
        goto free_tags;
    }

    zero_disk->major = major;
    zero_disk->first_minor = 0;
    zero_disk->minors = 1;
    zero_disk->fops = &disk_operations;
    zero_disk->flags |= GENHD_FL_NO_PART;
    strscpy(zero_disk->disk_name, DEVICE_NAME, DISK_NAME_LEN);
    set_capacity(zero_disk, (sector_t)size_mb * 2048);
    set_disk_ro(zero_disk, true);

    result = add_disk(zero_disk);
    if (result)
        goto free_disk;

    pr_info("zeroblock: создано /dev/zeroblock, %u МиБ, только чтение\n", size_mb);
    return 0;

free_disk:
    put_disk(zero_disk);
free_tags:
    blk_mq_free_tag_set(&tag_set);
free_major:
    unregister_blkdev(major, DEVICE_NAME);
    return result;
}

static void __exit zero_exit(void)
{
    del_gendisk(zero_disk);
    put_disk(zero_disk);
    blk_mq_free_tag_set(&tag_set);
    unregister_blkdev(major, DEVICE_NAME);
    pr_info("zeroblock: устройство удалено\n");
}

module_init(zero_init);
module_exit(zero_exit);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Блочное устройство, возвращающее нули при чтении");
