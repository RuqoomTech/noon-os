// Copyright (c) 2008-2009 Nokia Corporation and/or its subsidiary(-ies).
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Initial Contributors:
// Nokia Corporation - initial contribution.
//
// Contributors:
//
// Description:
//

/**
 @file
 @internalComponent
*/

#ifndef MMTYPES_H
#define MMTYPES_H


#ifdef __AARCH64__	// NOON: table entries are 64-bit (ADR 0023)

typedef TUint64 TPde;	// NOON:

typedef TUint64 TPte;	// NOON:

#else	// NOON:

typedef TUint32 TPde;

typedef TUint32 TPte;

#endif	// NOON:


#endif


