// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\kernel\aarch64\cinit.cpp
// Noon OS file, not Symbian's: it follows ..\x86\cinit.cpp, by Nokia Corporation.
//

#include <aarch64_mem.h>
#include <e32uid.h>

TInt A::CreateVariant(const TAny* aFile, TInt aMode)
	{
	__KTRACE_OPT(KBOOT,Kern::Printf("A::CreateVariant aFile=%08x aMode=%08x", aFile, aMode));
	const TRomImageHeader& img = *(const TRomImageHeader*)aFile;
	TVariantInitialise2 f = (TVariantInitialise2)*((TLinAddr*)img.iExportDir); // ordinal 1
	__KTRACE_OPT(KBOOT,Kern::Printf("Calling Initialise %08x", f));
	AArch64::TheAsic = (Asic*)(*f)(0);
	__KTRACE_OPT(KBOOT,Kern::Printf("Initialise returned %08x", AArch64::TheAsic));
	if (!AArch64::TheAsic)
		return KErrGeneral;
	if (aMode)
		{
		TInt i;
		for (i=0; i<31; ++i)
			{
			if (aMode & (1<<i))
				{
				__KTRACE_OPT(KBOOT,Kern::Printf("Calling VariantInitialise with %d", i+1));
				TAny* p = (*f)(i+1);
				K::VariantData[i] = p;
				__KTRACE_OPT(KBOOT,Kern::Printf("VariantInitialise returns %08x", p));
				}
			}
		}
	return KErrNone;
	}

void A::Init1()
	{
	__KTRACE_OPT(KBOOT,Kern::Printf("A::Init1()"));

	// first phase ASIC/Variant initialisation
	AArch64::TheAsic->Init1();
	PP::NanoWaitCal=AArch64::TheAsic->NanoWaitCalibration();

	TMachineStartupType t=AArch64::TheAsic->StartupReason();
	if (t==EStartupWarmReset || t==EStartupPowerFail || t==EStartupKernelFault)
		{
		if (!P::CheckSuperPageSignature())
			t=EStartupColdReset;
		}
	TheSuperPage().iStartupReason=t;
	switch (t)
		{
	case EStartupCold:
	case EStartupColdReset:
	case EStartupNewOs:
	case EStartupSafeReset:
		K::ColdStart=ETrue;
		break;

	case EStartupPowerFail:
	case EStartupWarmReset:
	case EStartupKernelFault:
		K::ColdStart=EFalse;
		break;

	default:
		PP::Panic(PP::EInvalidStartupReason);
		}

	// initialise the interrupt/exception handlers
	// doesn't enable interrupts - NKern::Init() does that
	AArch64::Init1Interrupts();

	NTimerQ::Init1(AArch64::TheAsic->MsTickPeriod());
	}

void A::Init2()
	{
	__KTRACE_OPT(KBOOT,Kern::Printf("A::Init2()"));
	}

GLREF_C void InitDummyMsgQ();
void A::Init3()
	{
	__KTRACE_OPT(KBOOT,Kern::Printf("A::Init3()"));

	InitDummyMsgQ();
	AArch64::TheAsic->Init3();
	}
