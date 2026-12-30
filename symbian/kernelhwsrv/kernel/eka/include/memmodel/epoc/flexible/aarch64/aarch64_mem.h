// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\include\memmodel\epoc\flexible\aarch64\aarch64_mem.h
// Noon OS file, not Symbian's: the thread and the process of AArch64. The counterpart of
// ..\x86\x86_mem.h.
//

/**
 @file
 @internalComponent
*/

#ifndef __AARCH64_MEM_H__
#define __AARCH64_MEM_H__

#include <memmodel.h>
#include <mmboot.h>
#include <aarch64.h>

class DAArch64PlatThread : public DMemModelThread
	{
public:
	~DAArch64PlatThread();
	virtual TInt SetupContext(SThreadCreateInfo& aInfo);
	virtual TInt Context(TDes8& aDes);
	virtual void DoExit2();
public:
	friend class Monitor;
	};


class DAArch64PlatProcess : public DMemModelProcess
	{
public:
	virtual TInt GetNewThread(DThread*& aThread, SThreadCreateInfo& aInfo);
private:
	friend class Monitor;
	};


#endif	// __AARCH64_MEM_H__
