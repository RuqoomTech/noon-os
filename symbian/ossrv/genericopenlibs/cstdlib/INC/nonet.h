// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// Noon OS: what the C library needs of the socket and serial servers when neither is there.
// Every connection says KErrNotSupported.
//

#ifndef NONET_H
#define NONET_H

#include <e32std.h>

class TSockAddr : public TBuf8<0x20>
	{
public:
	TSockAddr() {}
	};

class TUSockAddr : public TSockAddr
	{
public:
	TUSockAddr() {}
	TUSockAddr(TAny*) {}
	TUSockAddr(TAny*, TUint) {}
	void Prepare(TAny*) {}
	void Set(TAny*, TUint) {}
	void Get(TAny*, unsigned long* aLength) {if (aLength) *aLength=0;}
	};

class ByteOrder
	{
public:
	static TUint16 Swap16(TUint aValue) {return __builtin_bswap16((TUint16)aValue);}
	static TUint32 Swap32(TUint aValue) {return __builtin_bswap32(aValue);}
	};

class RSocketServ : public RSessionBase
	{
public:
	TInt Connect(TUint =0) {return KErrNotSupported;}
	};

class RCommServ : public RSessionBase
	{
public:
	TInt Connect() {return KErrNotSupported;}
	};

/** Nobody makes one. */
class CFileDescBase;
const TInt KErrDndNameNotFound = -5120;
const TInt KErrDndAddrNotFound = -5121;

#endif
