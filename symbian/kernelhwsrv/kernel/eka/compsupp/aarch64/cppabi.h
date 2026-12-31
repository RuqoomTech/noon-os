// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\compsupp\aarch64\cppabi.h
// Noon OS file, not Symbian's: C++ exceptions on AArch64, which Symbian's leaves are made of.
// It does what ..\symaehabi does for ARM. The names that start with __cxa and _Unwind, and how
// they work together, are from the Itanium C++ ABI for exception handling:
// https://itanium-cxx-abi.github.io/cxx-abi/abi-eh.html
//

#ifndef __CPPABI_H__
#define __CPPABI_H__

#include <e32std.h>

/** The registers that a function must keep for its caller, and where it returns to. unwind_regs.S
knows this layout. */
struct TUnwindRegs
	{
	TUint64 iX[12];		// x19 to x30
	TUint64 iD[8];		// d8 to d15
	TUint64 iSp;
	TUint64 iPc;		// where the function is
	};

/** What the compiler describes a type with. A type is known by its name: every program and DLL
that throws or catches it has a description of its own. */
namespace std
{
class type_info
	{
public:
	virtual ~type_info();
	/** @return True if a handler for this type takes an object of type aThrown at aObject, which
	may then change: a base class can start further on in the object. */
	virtual bool Catches(const type_info& aThrown, TAny*& aObject) const;
	/** @return True if a class of this type has aBase as a base class that can be reached. */
	virtual bool HasBase(const type_info& aBase, TAny*& aObject) const;
	bool operator==(const type_info& aType) const;
public:
	const char* iName;
	};
}

/** Before every object that is thrown. */
struct TThrown
	{
	const std::type_info* iType;
	void (*iDestructor)(TAny*);
	TThrown* iNextCaught;
	TAny* iObject;			// what the handler gets
	TInt iHandlers;			// how many are at work with it. Less than 0: thrown again
	TInt iSlot;				// of TCppRTExceptionsGlobals, or less than 0: on the heap
	TUint64 iSpare;			// the object after this must be aligned to 16
	};

/** What each thread has, on its stack. Symbian's class has this name too. A leave must work when
there is no memory left, so there is room for a few exceptions here. */
class TCppRTExceptionsGlobals
	{
public:
	IMPORT_C TCppRTExceptionsGlobals();
	static TCppRTExceptionsGlobals& Get();
	TThrown* Alloc(TUint aSize);
	void Free(TThrown* aThrown);
public:
	enum {ESlots=4, ESlotSize=32};
	struct __attribute__((aligned(16))) SSlot
		{
		TThrown iThrown;
		TUint64 iObject[ESlotSize/8];
		};
	SSlot iSlots[ESlots];
	TUint iUsed;				// a bit for each
	TInt iUncaught;
	TThrown* iCaught;			// the last one first
	std::terminate_handler iTerminate;
	std::unexpected_handler iUnexpected;
	};

extern "C"
{
/** Goes to the first code above aRegs that wants to see aThrown. */
void UnwindTo(TThrown* aThrown, TUnwindRegs& aRegs) __NORETURN__;
void UnwindContinue(TThrown* aThrown, TInt aSelector, const TUnwindRegs& aRegs) __NORETURN__;
}

#endif
