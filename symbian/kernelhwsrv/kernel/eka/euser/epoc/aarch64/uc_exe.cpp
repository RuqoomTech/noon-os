// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_exe.cpp
// Noon OS file, not Symbian's: how a program and its threads start. It follows
// ..\x86\uc_exe.cpp, by Nokia Corporation.
//

#include "statics.inl"
#include <u32exec.h>
#include <e32svr.h>
#include <e32panic.h>
#include "../../../compsupp/aarch64/cppabi.h"

_LIT(KLitUser,"USER");

GLREF_C TInt E32Main();

static void globalDestructorFunc()
	{
	destroyStatics();
	}

/** Runs the thread's function, as CallThrdProcEntry in ..\..\..\compsupp\symaehabi\callfirstprocessfn.cpp.
A leave that no TRAP takes ends here. */
static TInt CallThrdProcEntry(TBool aNotFirst, SStdEpocThreadCreateInfo& aInfo)
	{
	TCppRTExceptionsGlobals globals;
	TInt r = KErrNone;
	if (!aNotFirst)
		{
		// Init statics for implicitly linked DLLs
		User::InitProcess();

		// Init statics for EXE
		constructStatics();
		}
	try	{
		r = aNotFirst ? (*aInfo.iFunction)(aInfo.iPtr) : E32Main();
		}
	catch (XLeaveException&)
		{
		User::Panic(KLitUser, EUserLeaveWithoutTrap);
		}
	return r;
	}

extern "C" void RunThread(TBool aNotFirst, SThreadCreateInfo& aInfo)
	{
	SStdEpocThreadCreateInfo& cinfo = (SStdEpocThreadCreateInfo&)aInfo;

#ifdef USE_INSTRUMENTED_HEAP
	cinfo.iFlags |= ETraceHeapAllocs;
#elif defined(ENABLE_HEAP_MONITORING)
	cinfo.iFlags |= ETraceHeapAllocs|EMonitorHeapMemory;
#endif
	TInt r = UserHeap::SetupThreadHeap(aNotFirst, cinfo);

	if (r==KErrNone)
		r = UserSvr::DllSetTls(KGlobalDestructorTlsKey, KDllUid_Special, (TAny*)globalDestructorFunc);

	if (r==KErrNone)
		r = CallThrdProcEntry(aNotFirst, cinfo);
	User::Exit(r);
	}

extern "C" void CallUserInvariant()
	{
	User::Invariant();
	}

extern "C" void CallUserHandleException(TAny* aFrame)
	{
	User::HandleException(aFrame);
	}
