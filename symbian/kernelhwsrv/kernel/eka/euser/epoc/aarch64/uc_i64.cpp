// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_i64.cpp
// Noon OS file, not Symbian's: 64-bit multiplication and division with both halves of the
// result. Symbian's are assembly for 32-bit processors.
//

#include <e32math.h>

EXPORT_C void Math::Mul64(Int64 aX, Int64 aY, Int64& aOutH, Uint64& aOutL)
/**
Multiply aX by aY to generate a 128 bit result.

@param aX     The first 64-bit operand.
@param aY     The second 64-bit operand.
@param aOutH  The high order 64 bits of the result.
@param aOutL  The low order  64 bits of the result.
*/
	{
	const __int128 r = (__int128)aX*aY;
	aOutH = (Int64)(r>>64);
	aOutL = (Uint64)r;
	}

EXPORT_C void Math::UMul64(Uint64 aX, Uint64 aY, Uint64& aOutH, Uint64& aOutL)
/**
Multiply aX by aY to generate a 128 bit result.

@param aX     The first 64-bit operand.
@param aY     The second 64-bit operand.
@param aOutH  The high order 64 bits of the result.
@param aOutL  The low order  64 bits of the result.
*/
	{
	const unsigned __int128 r = (unsigned __int128)aX*aY;
	aOutH = (Uint64)(r>>64);
	aOutL = (Uint64)r;
	}

/**
AArch64 gives 0 for a division by zero, without an exception. Symbian programs expect one.
*/
static inline void CheckDivisor(TBool aIsZero)
	{
	if (aIsZero)
		User::RaiseException(EExcIntegerDivideByZero);
	}

EXPORT_C Int64 Math::DivMod64(Int64 aDividend, Int64 aDivisor, Int64& aRemainder)
/**
Divides aDividend by aDivisor.

The quotient is returned, and the remainder is stored in aRemainder.
The remainder has same sign as the dividend.

@param aDividend The 64-bit dividend.
@param aDivisor  The 64-bit divisor.
@param aRemainder The 64-bit remainder.

@return The 64-bit quotient.
*/
	{
	CheckDivisor(aDivisor==0);
	const Int64 q = aDividend/aDivisor;
	aRemainder = aDividend-(Int64)((Uint64)q*(Uint64)aDivisor);
	return q;
	}

EXPORT_C Uint64 Math::UDivMod64(Uint64 aDividend, Uint64 aDivisor, Uint64& aRemainder)
/**
Divides aDividend by aDivisor.

The quotient is returned, and the remainder is stored in aRemainder.

@param aDividend The 64-bit dividend.
@param aDivisor  The 64-bit divisor.
@param aRemainder The 64-bit remainder.

@return The 64-bit quotient.
*/
	{
	CheckDivisor(aDivisor==0);
	const Uint64 q = aDividend/aDivisor;
	aRemainder = aDividend-q*aDivisor;
	return q;
	}
