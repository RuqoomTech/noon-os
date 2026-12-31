// Which local drives of the kernel belong to which driver on QEMU's virt board.
// Template: symbian/kernelhwsrv/bsptemplate/asspandvariant/template_variant/inc/variantmediadef.h.
// The file server gives local drives their letters (RFs::SetLocalDriveMapping).

#ifndef __VARIANTMEDIADEF_H__
#define __VARIANTMEDIADEF_H__

// Local drive 0: QEMU's virtual disk (medvirtio.pdd).
#define DISK_MEDIA EFixedMedia1
#define DISK_DRIVECOUNT 1
#define DISK_DRIVELIST 0
#define DISK_NUMMEDIA 1

// Local drive 1: the disk in memory (medint.pdd).
#define IRAM_DRIVECOUNT 1
#define IRAM_DRIVELIST 1
#define IRAM_NUMMEDIA 1
#define IRAM_DRIVENAME "IRam"

#endif
