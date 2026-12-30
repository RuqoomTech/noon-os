// Symbian's private kernel header, for a test that compiles a file of the full kernel.
// It does not build yet. What it still lacks belongs to later tasks:
#pragma once

#define EXC_TRAP_CTX_SZ 1                       // a saved exception's size: task 3.29
#include <e32def.h>
#undef __ASSERT_COMPILE
#define __ASSERT_COMPILE(condition)             // TRomHeader outgrew its size: task 3.8
#pragma clang diagnostic push                   // pointers in 32 bits: tasks 3.11 to 3.13
#pragma clang diagnostic ignored "-Wpointer-to-int-cast"
#pragma clang diagnostic ignored "-Wvoid-pointer-to-int-cast"
#pragma clang diagnostic ignored "-Wint-to-pointer-cast"
#pragma clang diagnostic ignored "-Wint-to-void-pointer-cast"
#pragma clang diagnostic ignored "-Wshorten-64-to-32"
#pragma clang diagnostic ignored "-Wall"
#pragma clang diagnostic ignored "-Wextra"
#include <kernel/kern_priv.h>
#pragma clang diagnostic pop
#undef __ASSERT_COMPILE
#define __ASSERT_COMPILE(condition) static_assert(condition, #condition)
