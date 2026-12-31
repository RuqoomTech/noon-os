<!--
SPDX-FileCopyrightText: 2026 RuqoomTech
SPDX-License-Identifier: Apache-2.0
-->

# adaptation/beagleboard — upstream record

A whole Symbian^3 package, copied byte for byte by `symbian/buildtools/import/package.py`
(ADR 0050). Changes of Noon OS are marked `NOON:` in each file; `git log` shows them.

| Field | Value |
| --- | --- |
| Repository | https://github.com/SymbianSource/oss.FCL.sf.adapt.beagleboard |
| Commit | `bc11555ace01edea88f2ed753d4938fae4c61295` |
| Commit date | 2010-11-29T13:27:18Z |
| License | As each file's own header says; for most, the Eclipse Public License v1.0 |

Left out:

- `omap3530/beagle_drivers/medwb/bld.inf`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/medwb/medwb.cpp`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/medwb/medwb.mmp`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/hal/cyashalbeagleboard.cpp`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/hal/cyashalbeagleboard.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/hal/cyashalbeagleboard_spi.cpp`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/hal/cyashalbeagleboard_spi.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyanch9.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyanerr.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyanmedia.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyanmisc.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyanregs.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyansdkversion.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyanstorage.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyantioch.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyantypes.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyanusb.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyas_cplus_end.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyas_cplus_start.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasch9.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyaserr.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyashal.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyashalcb.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyashaldef.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyashaldoc.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasmedia.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasmisc.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasmisc_dep.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasmtp.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasregs.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasstorage.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasstorage_dep.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyastfw_sd_mmc_rel_nopport.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyastfw_sd_mmc_rel_nopport_Ast121_68.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyastfw_sd_mmc_rel_silicon.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyastfw_sd_mmc_rel_silicon_Ast121_68.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyastoria.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyastsdkversion.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyastypes.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasusb.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasusb_dep.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/include/cyasusbdescs.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyascast.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasdevice.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasdma.c`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasdma.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasintr.c`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasintr.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyaslep2pep.c`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyaslep2pep.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyaslowlevel.c`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyaslowlevel.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasmisc.c`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasmisc_dep_impl.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasmtp.c`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasprotocol.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasstorage.c`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasstorage_dep_impl.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasusb.c`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/api/src/cyasusb_dep_impl.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/bld.inf`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/def/eabi/wbu.def`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/drivers/CyAsSymbianStorageDriver.cpp`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/drivers/CyAsSymbianStorageDriver.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/drivers/cyasusbinit.cpp`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/drivers/cyasusbinit.h`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/wb.cpp`: Cypress's driver, marked as confidential
- `omap3530/beagle_drivers/wb/wb.mmp`: Cypress's driver, marked as confidential
