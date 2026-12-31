/*
* Copyright (c) 2026 Noon OS contributors.
* All rights reserved.
* This component and the accompanying materials are made available
* under the terms of "Eclipse Public License v1.0"
* which accompanies this distribution, and is available
* at the URL "http://www.eclipse.org/legal/epl-v10.html".
*
* Description: The client side of MifHeader.cdl, as Symbian's CDL compiler writes it (compare
*              layoutpack.cdl.h). That tool made this file in each build, so it was not released.
*
*/

#ifndef MIFHEADER_CDL
#define MIFHEADER_CDL

#include <CdlEngine.h>
#include <mifheader.cdl.common.h>

namespace MifHeader
{

class CInstance : public CCdlInstance
	{
public:
	enum { ETypeId = KCdlInterfaceUidValue };

	inline static CInstance* NewL(const TCdlRef& aRef, const CCdlInstance* aSubLayer = NULL)
		{ return (CInstance*) CCdlInstance::NewL(aRef, &KCdlInterface, aSubLayer); }
	inline static CInstance* NewL(const TDesC& aLibName, TInt aImplId, const CCdlInstance* aSubLayer = NULL)
		{ TCdlRef ref = { aImplId, { KCdlInterfaceUidValue }, &aLibName }; return NewL(ref, aSubLayer); }

	inline TCdlArray<TMifBitmapOffsetElement> const& indicies() const
		{ return *(TCdlArray<TMifBitmapOffsetElement> const*)(GetData(EApiId_indicies)); }

private:
	CInstance();
	};

} // end of namespace MifHeader
#endif // MIFHEADER_CDL
