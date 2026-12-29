// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\common\aarch64\cmem.cpp
// Noon OS file, not Symbian's: memory functions. Only those that the nanokernel needs so
// far. Every access is aligned, because unaligned ones fault while the MMU is off.
//

#include <aarch64.h>
#include <e32cmn.h>

// Without this, Clang may see that a loop fills or copies memory and replace it with a call
// to memset or memcpy: here, the function itself.
#define	__NO_BUILTIN	__attribute__((no_builtin))

extern "C" {

TAny* memclr(TAny* aTrg, unsigned int aLength)
	{
	return memset(aTrg, 0, aLength);
	}

// Clang also calls this one by itself, to clear a structure.
__NO_BUILTIN TAny* memset(TAny* aTrg, TInt aValue, unsigned int aLength)
	{
	TUint8* p = (TUint8*)aTrg;
	TUint8* const end = p + aLength;
	while (p < end && ((TUintPtr)p & 7))
		*p++ = (TUint8)aValue;
	const TUint64 fill = (TUint8)aValue * UI64LIT(0x0101010101010101);
	for (; end - p >= 8; p += 8)
		*(TUint64*)p = fill;
	while (p < end)
		*p++ = (TUint8)aValue;
	return aTrg;
	}

// Copies whole 32-bit words. The blocks may overlap, as in Symbian's versions.
__NO_BUILTIN TAny* wordmove(TAny* aTrg, const TAny* aSrc, unsigned int aLength)
	{
	TUint32* t = (TUint32*)aTrg;
	const TUint32* s = (const TUint32*)aSrc;
	TUint32 n = aLength >> 2;
	if (t < s)
		{
		while (n--)
			*t++ = *s++;
		}
	else if (t > s)
		{
		t += n;
		s += n;
		while (n--)
			*--t = *--s;
		}
	return aTrg;
	}

}
