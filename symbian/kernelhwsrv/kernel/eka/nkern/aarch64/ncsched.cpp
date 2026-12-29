// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncsched.cpp
// Noon OS file, not Symbian's: the thread switch, interrupts off and on, and the kernel
// lock. Stubs until Phase 2.
//

#include <aarch64.h>

__STUB void TScheduler::Reschedule()
	{ __STUB_STOP(); }

__STUB void TScheduler::YieldTo(NThreadBase* /*aThread*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C TInt NKern::DisableAllInterrupts()
	{ __STUB_STOP(); }

__STUB EXPORT_C void NKern::EnableAllInterrupts()
	{ __STUB_STOP(); }

__STUB EXPORT_C void NKern::RestoreInterrupts(TInt /*aLevel*/)
	{ __STUB_STOP(); }

__STUB EXPORT_C void NKern::Lock()
	{ __STUB_STOP(); }

__STUB EXPORT_C NThread* NKern::LockC()
	{ __STUB_STOP(); }

__STUB EXPORT_C void NKern::Unlock()
	{ __STUB_STOP(); }

__STUB EXPORT_C TBool NKern::PreemptionPoint()
	{ __STUB_STOP(); }
