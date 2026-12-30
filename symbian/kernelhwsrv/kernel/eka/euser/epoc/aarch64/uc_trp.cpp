// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_trp.cpp
// Noon OS file, not Symbian's: leaves. It follows ..\x86\uc_trp.cpp, by Nokia Corporation.
//

#include <u32std.h>
#include <u32exec.h>
#include <e32panic.h>

GLREF_C void Panic(TCdtPanic);

extern "C" void DoLeave(TTrap* aFrame);

__ASSERT_COMPILE(_FOFF(TTrap,iState) == 0);
__ASSERT_COMPILE(TTrap::EMaxState*8 >= 168);		// uc_trap.S

extern "C" TInt DoTrap(TTrap* aFrame, TInt& aResult)
	{
	aResult = KErrNone;
	aFrame->iResult = &aResult;
	TTrapHandler* pH=Exec::PushTrapFrame(aFrame);
	if (pH)
		pH->Trap();
	return 0;
	}

EXPORT_C void User::Leave(TInt aReason)
/**
Leaves the currently executing function, unwinds the call stack, and returns
from the most recently entered trap harness.

@param aReason The value returned from the most recent call to TRAP or TRAPD.
               This is known as the reason code and, typically, it gives the
               reason for the environment or user error causing this leave
               to occur.

@see TRAP
@see TRAPD
*/
	{
	TTrap* pF=Exec::PopTrapFrame();
	if (!pF)
		::Panic(EUserLeaveWithoutTrap);
	*pF->iResult=aReason;
	TTrapHandler* pH=pF->iHandler;
	if (pH)
		pH->Leave(aReason);
	DoLeave(pF);
	}
