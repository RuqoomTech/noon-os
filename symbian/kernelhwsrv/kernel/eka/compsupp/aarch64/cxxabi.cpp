// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\compsupp\aarch64\cxxabi.cpp
// Noon OS file, not Symbian's: what the compiler calls for throw, catch and rethrow, and how
// it is decided whether a handler takes an exception. See cppabi.h.
//

#include "cppabi.h"
#include <e32svr.h>
#include <u32std.h>

/** In the list of values that each thread keeps. KGlobalDestructorTlsKey is -1, and
..\\..\\euser\\us_func.cpp has -2. */
const TInt KExceptionTlsKey=-3;

__ASSERT_COMPILE(sizeof(TThrown)%16==0);
__ASSERT_COMPILE(sizeof(TUnwindRegs)==176);		// unwind_regs.S
__ASSERT_COMPILE(_FOFF(TUnwindRegs,iD)==96);
__ASSERT_COMPILE(_FOFF(TUnwindRegs,iSp)==160);
__ASSERT_COMPILE(_FOFF(TUnwindRegs,iPc)==168);

//
// The thread's own part
//

EXPORT_C TCppRTExceptionsGlobals::TCppRTExceptionsGlobals()
	: iUsed(0), iUncaught(0), iCaught(NULL), iTerminate(NULL), iUnexpected(NULL)
	{
	if (UserSvr::DllSetTls(KExceptionTlsKey, KDllUid_Special, this)!=KErrNone)
		std::terminate();
	}

TCppRTExceptionsGlobals& TCppRTExceptionsGlobals::Get()
	{
	return *(TCppRTExceptionsGlobals*)UserSvr::DllTls(KExceptionTlsKey, KDllUid_Special);
	}

/** The room on the stack first: a leave then takes nothing from the heap, and is faster. */
TThrown* TCppRTExceptionsGlobals::Alloc(TUint aSize)
	{
	if (aSize<=ESlotSize)
		{
		for (TInt i=0; i<ESlots; ++i)
			{
			if (!(iUsed & 1u<<i))
				{
				iUsed|=1u<<i;
				iSlots[i].iThrown.iSlot=i;
				return &iSlots[i].iThrown;
				}
			}
		}
	TThrown* thrown=(TThrown*)User::Alloc((TInt)(aSize+sizeof(TThrown)));
	if (thrown)
		thrown->iSlot=-1;
	return thrown;
	}

void TCppRTExceptionsGlobals::Free(TThrown* aThrown)
	{
	if (aThrown->iSlot>=0)
		iUsed&=~(1u<<aThrown->iSlot);
	else
		User::Free(aThrown);
	}

//
// Handlers for what nobody catches
//

EXPORT_C void std::terminate()
	{
	TCppRTExceptionsGlobals* globals=&TCppRTExceptionsGlobals::Get();
	if (globals && globals->iTerminate)
		globals->iTerminate();
	RThread().Kill(KErrAbort);		// as Symbian's __rt_abort(), in ..\rvct\rtabort.cpp
	FOREVER
		{}
	}

EXPORT_C void std::unexpected()
	{
	TCppRTExceptionsGlobals& globals=TCppRTExceptionsGlobals::Get();
	if (globals.iUnexpected)
		globals.iUnexpected();
	std::terminate();
	}

EXPORT_C std::terminate_handler std::set_terminate(std::terminate_handler aHandler) throw()
	{
	TCppRTExceptionsGlobals& globals=TCppRTExceptionsGlobals::Get();
	const std::terminate_handler old=globals.iTerminate;
	globals.iTerminate=aHandler;
	return old;
	}

EXPORT_C std::unexpected_handler std::set_unexpected(std::unexpected_handler aHandler) throw()
	{
	TCppRTExceptionsGlobals& globals=TCppRTExceptionsGlobals::Get();
	const std::unexpected_handler old=globals.iUnexpected;
	globals.iUnexpected=aHandler;
	return old;
	}

EXPORT_C bool std::uncaught_exception()
	{
	return TCppRTExceptionsGlobals::Get().iUncaught>0;
	}

//
// What the compiler calls. unwind_regs.S has __cxa_throw, __cxa_rethrow and _Unwind_Resume
//

extern "C"
{

EXPORT_C TAny* __cxa_allocate_exception(T_Size aSize)
	{
	TThrown* thrown=TCppRTExceptionsGlobals::Get().Alloc((TUint)aSize);
	if (!thrown)
		std::terminate();
	return thrown+1;
	}

EXPORT_C void __cxa_free_exception(TAny* aObject)
	{
	TCppRTExceptionsGlobals::Get().Free((TThrown*)aObject-1);
	}

void CxaThrow(TAny* aObject, const std::type_info* aType, void (*aDestructor)(TAny*), TUnwindRegs& aRegs)
	{
	TThrown* thrown=(TThrown*)aObject-1;
	thrown->iType=aType;
	thrown->iDestructor=aDestructor;
	thrown->iNextCaught=NULL;
	thrown->iObject=aObject;
	thrown->iHandlers=0;
	++TCppRTExceptionsGlobals::Get().iUncaught;
	UnwindTo(thrown, aRegs);
	}

void CxaRethrow(TUnwindRegs& aRegs)
	{
	TCppRTExceptionsGlobals& globals=TCppRTExceptionsGlobals::Get();
	TThrown* thrown=globals.iCaught;
	if (!thrown)
		std::terminate();			// "throw;" outside a handler
	thrown->iHandlers=-thrown->iHandlers;
	++globals.iUncaught;
	UnwindTo(thrown, aRegs);
	}

EXPORT_C TAny* __cxa_get_exception_ptr(TThrown* aThrown)
	{
	return aThrown->iObject;
	}

EXPORT_C TAny* __cxa_begin_catch(TThrown* aThrown)
	{
	TCppRTExceptionsGlobals& globals=TCppRTExceptionsGlobals::Get();
	aThrown->iHandlers=(aThrown->iHandlers<0 ? -aThrown->iHandlers : aThrown->iHandlers)+1;
	if (globals.iCaught!=aThrown)
		{
		aThrown->iNextCaught=globals.iCaught;
		globals.iCaught=aThrown;
		}
	--globals.iUncaught;
	return aThrown->iObject;
	}

EXPORT_C void __cxa_end_catch()
	{
	TCppRTExceptionsGlobals& globals=TCppRTExceptionsGlobals::Get();
	TThrown* thrown=globals.iCaught;
	if (!thrown)
		return;
	if (thrown->iHandlers<0)
		{
		if (++thrown->iHandlers==0)
			globals.iCaught=thrown->iNextCaught;	// thrown again, so it lives on
		}
	else if (--thrown->iHandlers==0)
		{
		globals.iCaught=thrown->iNextCaught;
		if (thrown->iDestructor)
			thrown->iDestructor(thrown+1);
		globals.Free(thrown);
		}
	}

/** An exception that "throw (A, B)" does not allow. */
EXPORT_C void __cxa_call_unexpected(TThrown* aThrown)
	{
	__cxa_begin_catch(aThrown);
	std::unexpected();
	}

/** The tables name it, but UnwindTo() reads them by itself and never calls it. */
EXPORT_C void __gxx_personality_v0()
	{
	std::terminate();
	}

}

//
// Types. The compiler makes the objects; their names and members are those of the C++ ABI,
// chapter 2.9.5: https://itanium-cxx-abi.github.io/cxx-abi/abi.html#rtti-layout
//

std::type_info::~type_info()
	{}

bool std::type_info::operator==(const std::type_info& aType) const
	{
	if (iName==aType.iName)
		return true;
	const char* a=iName;
	const char* b=aType.iName;
	while (*a && *a==*b)
		{
		++a;
		++b;
		}
	return *a==*b;
	}

bool std::type_info::Catches(const std::type_info& aThrown, TAny*& /*aObject*/) const
	{
	return *this==aThrown;
	}

bool std::type_info::HasBase(const std::type_info& aBase, TAny*& /*aObject*/) const
	{
	return *this==aBase;
	}

namespace __cxxabiv1
{

/** int, char and so on, and pointers to them. The compiler puts their descriptions here. */
class EXPORT_C __fundamental_type_info : public std::type_info
	{
public:
	virtual ~__fundamental_type_info();
	};
__fundamental_type_info::~__fundamental_type_info()
	{}

class __array_type_info : public std::type_info
	{
public:
	virtual ~__array_type_info();
	};
__array_type_info::~__array_type_info()
	{}

class __function_type_info : public std::type_info
	{
public:
	virtual ~__function_type_info();
	};
__function_type_info::~__function_type_info()
	{}

class __enum_type_info : public std::type_info
	{
public:
	virtual ~__enum_type_info();
	};
__enum_type_info::~__enum_type_info()
	{}

/** A class without a base class. */
class __class_type_info : public std::type_info
	{
public:
	virtual ~__class_type_info();
	virtual bool Catches(const std::type_info& aThrown, TAny*& aObject) const;
	};

__class_type_info::~__class_type_info()
	{}

bool __class_type_info::Catches(const std::type_info& aThrown, TAny*& aObject) const
	{
	return aThrown.HasBase(*this, aObject);
	}

/** A class with one base class, which starts where the class does. */
class __si_class_type_info : public __class_type_info
	{
public:
	virtual ~__si_class_type_info();
	virtual bool HasBase(const std::type_info& aBase, TAny*& aObject) const;
public:
	const __class_type_info* iBase;
	};

__si_class_type_info::~__si_class_type_info()
	{}

bool __si_class_type_info::HasBase(const std::type_info& aBase, TAny*& aObject) const
	{
	return *this==aBase || iBase->HasBase(aBase, aObject);
	}

/** A class with other base classes. */
class __vmi_class_type_info : public __class_type_info
	{
public:
	virtual ~__vmi_class_type_info();
	virtual bool HasBase(const std::type_info& aBase, TAny*& aObject) const;
public:
	enum {EVirtual=1, EPublic=2, EOffsetShift=8};
	struct SBase
		{
		const __class_type_info* iType;
		TInt64 iOffsetFlags;
		};
	TUint32 iFlags;
	TUint32 iCount;
	SBase iBases[1];
	};

__vmi_class_type_info::~__vmi_class_type_info()
	{}

bool __vmi_class_type_info::HasBase(const std::type_info& aBase, TAny*& aObject) const
	{
	if (*this==aBase)
		return true;
	for (TUint i=0; i<iCount; ++i)
		{
		const SBase& base=iBases[i];
		if (!(base.iOffsetFlags & EPublic))
			continue;
		TInt64 offset=base.iOffsetFlags>>EOffsetShift;
		TUint8* object=(TUint8*)aObject;
		if (object)			// NULL: a pointer to nothing was thrown
			{
			if (base.iOffsetFlags & EVirtual)	// then it is an offset in the table of functions
				offset=*(const TInt64*)(*(const TUint8* const*)object+offset);
			object+=offset;
			}
		TAny* found=object;
		if (base.iType->HasBase(aBase, found))
			{
			aObject=found;
			return true;
			}
		}
	return false;
	}

class __pbase_type_info : public std::type_info
	{
public:
	virtual ~__pbase_type_info();
public:
	enum {EQualifiers=7};			// const, volatile, restrict
	TUint32 iFlags;
	const std::type_info* iPointee;
	};

__pbase_type_info::~__pbase_type_info()
	{}

class __pointer_type_info : public __pbase_type_info
	{
public:
	virtual ~__pointer_type_info();
	virtual bool Catches(const std::type_info& aThrown, TAny*& aObject) const;
	};

__pointer_type_info::~__pointer_type_info()
	{}

/** A handler for a pointer gets the pointer itself, not where it is. */
bool __pointer_type_info::Catches(const std::type_info& aThrown, TAny*& aObject) const
	{
	if (aThrown.iName[0]!='P')
		return false;
	TAny* pointer=*(TAny**)aObject;
	if (!(*this==aThrown))
		{
		const __pbase_type_info& thrown=(const __pbase_type_info&)aThrown;
		if (thrown.iFlags & ~iFlags & EQualifiers)
			return false;			// it would lose a "const"
		const TBool isVoid=iPointee->iName[0]=='v' && !iPointee->iName[1];
		if (!isVoid && !thrown.iPointee->HasBase(*iPointee, pointer))
			return false;
		}
	aObject=pointer;
	return true;
	}

class __pointer_to_member_type_info : public __pbase_type_info
	{
public:
	virtual ~__pointer_to_member_type_info();
public:
	const __class_type_info* iClass;
	};

__pointer_to_member_type_info::~__pointer_to_member_type_info()
	{}

}
