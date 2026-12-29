// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\nkern\aarch64\ncthrd.cpp
// Noon OS file, not Symbian's: thread creation and exit. Stubs until Phase 2.
//

#include <aarch64.h>

// Called by a thread when it first runs
extern "C" void __StartThread();

__STUB void __StartThread()
	{ __STUB_STOP(); }

__STUB TInt NThread::Create(SNThreadCreateInfo& /*aInfo*/, TBool /*aInitial*/)
	{ __STUB_STOP(); }

__STUB void NThreadBase::OnKill()
	{ __STUB_STOP(); }

__STUB void NThreadBase::OnExit()
	{ __STUB_STOP(); }

__STUB void NThreadBase::ForceExit()
	{ __STUB_STOP(); }
