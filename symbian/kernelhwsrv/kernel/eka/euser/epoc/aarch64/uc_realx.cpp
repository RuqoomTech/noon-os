// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\euser\epoc\aarch64\uc_realx.cpp
// Noon OS file, not Symbian's: numbers with 64 bits of precision, in C++. Symbian has them in
// assembly only. The results, the rounding and the error codes follow ..\arm\uc_realx.cia, by
// Nokia Corporation.
//

#include <u32std.h>
#include <e32math.h>

const TInt KExpInfinite = 0xFFFF;			// also for NaN
const TInt KExpBias = 0x7FFF;
const TUint8 KExact = 0;
const TUint8 KRoundedDown = 1;
const TUint8 KRoundedUp = 2;
const TUint64 KTopBit = (TUint64)1<<63;		// the integer bit of a mantissa
const TUint64 KQuietBit = (TUint64)1<<62;	// tells a quiet NaN from a signalling one

typedef unsigned __int128 TUint128;

/** A TRealX with its mantissa in one piece. */
struct SReal
	{
	inline SReal() {}
	inline SReal(const TRealX& aVal)
		: iMant(((TUint64)aVal.iMantHi<<32)|aVal.iMantLo), iExp(aVal.iExp),
		iSign((TUint8)(aVal.iSign&1)), iFlag(aVal.iFlag) {}
	inline void Put(TRealX& aVal) const;
	inline void Set(TUint64 aMant, TInt aExp, TUint8 aSign, TUint8 aFlag=KExact)
		{ iMant=aMant; iExp=aExp; iSign=aSign; iFlag=aFlag; }
	inline void SetZero(TUint8 aSign) { Set(0, 0, aSign); }
	inline void SetInfinite(TUint8 aSign) { Set(KTopBit, KExpInfinite, aSign); }
	inline TInt SetIndefinite() { Set(KTopBit|KQuietBit, KExpInfinite, 1); return KErrArgument; }
	inline TBool IsZero() const { return iExp==0; }
	inline TBool IsSpecial() const { return iExp==KExpInfinite; }		// infinite or NaN
	inline TBool IsNaN() const { return IsSpecial() && iMant!=KTopBit; }

	TUint64 iMant;
	TInt iExp;
	TUint8 iSign;		// 1 if negative
	TUint8 iFlag;
	};

inline void SReal::Put(TRealX& aVal) const
	{
	aVal.iMantLo=(TUint32)iMant;
	aVal.iMantHi=(TUint32)(iMant>>32);
	aVal.iSign=(TInt8)iSign;
	aVal.iFlag=iFlag;
	aVal.iExp=(TUint16)iExp;
	}

inline TInt LeadingZeros(TUint64 aVal)
	{ return __builtin_clzll(aVal); }

GLDEF_C void PanicOverUnderflowDividebyZero(const TInt aErr)
	{
	User::Panic(_L("MATHX"),aErr);
	}

static inline void Check(TInt aErr)
	{
	if (aErr!=KErrNone)
		PanicOverUnderflowDividebyZero(aErr);
	}

/******************************************************************************
 * Conversions to TRealX
 ******************************************************************************/

static void FromUint64(SReal& aRes, TUint64 aVal, TUint8 aSign)
	{
	if (aVal==0)
		{
		aRes.SetZero(0);
		return;
		}
	const TInt n=LeadingZeros(aVal);
	aRes.Set(aVal<<n, KExpBias+63-n, aSign);
	}

static inline void FromInt64(SReal& aRes, TInt64 aVal)
	{
	FromUint64(aRes, aVal<0 ? 0-(TUint64)aVal : (TUint64)aVal, aVal<0);
	}

/**
aBits is a number in the format of the processor, with aMantBits bits of mantissa and
aExpBits of exponent.

@return KErrNone, KErrOverflow for infinity or KErrArgument for a NaN.
*/
static TInt FromReal(SReal& aRes, TUint64 aBits, TInt aMantBits, TInt aExpBits)
	{
	const TInt maxExp=(1<<aExpBits)-1;
	const TInt bias=KExpBias-(maxExp>>1);
	const TUint8 sign=(TUint8)(aBits>>(aMantBits+aExpBits));
	const TInt exp=(TInt)(aBits>>aMantBits)&maxExp;
	const TUint64 mant=aBits<<(63-aMantBits)&~KTopBit;
	if (exp==maxExp)
		{
		aRes.Set(mant|KTopBit, KExpInfinite, sign);
		return mant ? KErrArgument : KErrOverflow;
		}
	if (exp!=0)
		aRes.Set(mant|KTopBit, exp+bias, sign);
	else if (mant==0)
		aRes.SetZero(sign);
	else								// denormal
		{
		const TInt n=LeadingZeros(mant);
		aRes.Set(mant<<n, bias+1-n, sign);
		}
	return KErrNone;
	}

static inline TInt FromReal32(SReal& aRes, TReal32 aVal)
	{
	union { TReal32 iReal; TUint32 iBits; } u;
	u.iReal=aVal;
	return FromReal(aRes, u.iBits, 23, 8);
	}

static inline TInt FromReal64(SReal& aRes, TReal64 aVal)
	{
	union { TReal64 iReal; TUint64 iBits; } u;
	u.iReal=aVal;
	return FromReal(aRes, u.iBits, 52, 11);
	}

/******************************************************************************
 * Conversions from TRealX
 ******************************************************************************/

/**
The opposite of FromReal(). It rounds to the nearest, and halves to even. If the number was
rounded before, that decides about a half.

@return The bits. aErr is KErrNone, KErrOverflow, KErrUnderflow or, for a NaN, KErrArgument.
*/
static TUint64 ToReal(SReal aVal, TInt aMantBits, TInt aExpBits, TInt& aErr)
	{
	const TInt maxExp=(1<<aExpBits)-1;
	const TInt shift=63-aMantBits;		// this many low bits do not fit
	const TUint64 sign=(TUint64)aVal.iSign<<(aMantBits+aExpBits);
	const TUint64 infinity=(TUint64)maxExp<<aMantBits;
	TInt exp=aVal.iExp-(KExpBias-(maxExp>>1));
	TUint64 mant=aVal.iMant;
	if (exp>=maxExp)
		{
		const TUint64 rest=aVal.IsSpecial() ? (mant&~KTopBit)>>shift : 0;
		aErr=rest ? KErrArgument : KErrOverflow;
		return sign|infinity|rest;
		}
	if (exp<=0)
		{
		if (exp < -aMantBits)
			{
			aErr=aVal.IsZero() ? KErrNone : KErrUnderflow;
			return sign;
			}
		const TInt n=1-exp;				// 1 to 53
		if (mant<<(64-n))
			aVal.iFlag=KRoundedDown;
		mant>>=n;
		exp=0;
		}
	const TUint64 half=(TUint64)1<<(shift-1);
	const TUint64 rest=mant&(2*half-1);
	const TUint64 unit=2*half;
	if (rest>half || (rest==half && aVal.iFlag!=KRoundedUp && (aVal.iFlag==KRoundedDown || (mant&unit))))
		{
		mant+=unit;
		if (mant<unit)					// carry
			{
			mant=KTopBit;
			++exp;
			}
		else if ((mant&KTopBit) && exp<1)
			exp=1;
		}
	const TUint64 bits=((TUint64)exp<<aMantBits)|((mant&~KTopBit)>>shift);
	aErr=exp==maxExp ? KErrOverflow : bits==0 ? KErrUnderflow : KErrNone;
	return sign|bits;
	}

static inline TReal32 ToReal32(const SReal& aVal, TInt& aErr)
	{
	union { TReal32 iReal; TUint32 iBits; } u;
	u.iBits=(TUint32)ToReal(aVal, 23, 8, aErr);
	return u.iReal;
	}

static inline TReal64 ToReal64(const SReal& aVal, TInt& aErr)
	{
	union { TReal64 iReal; TUint64 iBits; } u;
	u.iBits=ToReal(aVal, 52, 11, aErr);
	return u.iReal;
	}

/******************************************************************************
 * Arithmetic: a = a op b, with the error code as the result
 ******************************************************************************/

/** The result when at least one is a NaN: the one with the larger mantissa, made quiet. */
static TInt PropagateNaN(SReal& a, const SReal& b)
	{
	if (!a.IsSpecial() || (b.IsSpecial() && a.iMant<b.iMant))
		a=b;
	a.iMant|=KQuietBit;
	return KErrArgument;
	}

/** Rounds a 128-bit mantissa whose top bit is set. aExp may be out of range. */
static TInt Round(SReal& aRes, TUint128 aMant, TInt aExp, TUint8 aSign)
	{
	TUint64 mant=(TUint64)(aMant>>64);
	const TUint64 rest=(TUint64)aMant;
	TUint8 flag=KExact;
	if (rest>KTopBit || (rest==KTopBit && (mant&1)))
		{
		flag=KRoundedUp;
		if (++mant==0)
			{
			mant=KTopBit;
			++aExp;
			}
		}
	else if (rest)
		flag=KRoundedDown;
	if (aExp>=KExpInfinite)
		{
		aRes.SetInfinite(aSign);
		return KErrOverflow;
		}
	if (aExp<=0)
		{
		aRes.SetZero(aSign);
		return KErrUnderflow;
		}
	aRes.Set(mant, aExp, aSign, flag);
	return KErrNone;
	}

static TInt Add(SReal& a, SReal b)
	{
	a.iFlag=KExact;
	b.iFlag=KExact;
	if (a.IsSpecial() || b.IsSpecial())
		{
		if (a.IsNaN() || b.IsNaN())
			return PropagateNaN(a, b);
		if (a.IsSpecial() && b.IsSpecial() && a.iSign!=b.iSign)
			return a.SetIndefinite();
		if (!a.IsSpecial())
			a=b;
		return KErrOverflow;
		}
	if (b.IsZero())
		{
		if (a.IsZero())
			a.iSign&=b.iSign;			// -0 only if both are
		return KErrNone;
		}
	if (a.IsZero())
		{
		a=b;
		return KErrNone;
		}
	if (a.iExp<b.iExp)
		{
		const SReal t=a;
		a=b;
		b=t;
		}
	const TInt n=a.iExp-b.iExp;
	if (n>64)							// b is too small to change a
		{
		a.iFlag=a.iSign==b.iSign ? KRoundedDown : KRoundedUp;
		return KErrNone;
		}
	const TUint128 x=(TUint128)a.iMant<<64;
	const TUint128 y=((TUint128)b.iMant<<64)>>n;
	if (a.iSign==b.iSign)
		{
		TUint128 sum=x+y;
		TInt exp=a.iExp;
		if (sum<x)						// carry
			{
			// The bit that falls out still counts when the rest is a half.
			sum=(sum>>1)|(sum&1)|((TUint128)1<<127);
			++exp;
			}
		return Round(a, sum, exp, a.iSign);
		}
	if (x==y)
		{
		a.SetZero(0);
		return KErrNone;
		}
	TUint128 d=x>y ? x-y : y-x;
	const TUint8 sign=x>y ? a.iSign : b.iSign;
	const TUint64 hi=(TUint64)(d>>64);
	const TInt s=hi ? LeadingZeros(hi) : 64+LeadingZeros((TUint64)d);
	return Round(a, d<<s, a.iExp-s, sign);
	}

static inline TInt Subtract(SReal& a, SReal b)
	{
	b.iSign^=1;
	return Add(a, b);
	}

static TInt Multiply(SReal& a, const SReal& b)
	{
	a.iFlag=KExact;
	a.iSign^=b.iSign;
	if (a.IsSpecial() || b.IsSpecial())
		{
		if (a.IsNaN() || b.IsNaN())
			return PropagateNaN(a, b);
		if (a.IsZero() || b.IsZero())
			return a.SetIndefinite();
		a.SetInfinite(a.iSign);
		return KErrOverflow;
		}
	if (a.IsZero() || b.IsZero())
		{
		a.SetZero(a.iSign);
		return KErrNone;
		}
	TUint128 m=(TUint128)a.iMant*b.iMant;
	TInt exp=a.iExp+b.iExp-(KExpBias-1);
	if (!(m>>127))
		{
		m<<=1;
		--exp;
		}
	return Round(a, m, exp, a.iSign);
	}

/**
Divides aHi:aLo by aDiv, whose top bit is set and which is more than aHi. This is division on
paper with 32-bit digits. The compiler would call a library function for 128-bit division.
*/
static TUint64 Divide128(TUint64 aHi, TUint64 aLo, TUint64 aDiv, TUint64& aRem)
	{
	const TUint64 d1=aDiv>>32;
	const TUint64 d0=(TUint32)aDiv;
	TUint64 q=0;
	TUint64 rem=aHi;
	for (TInt i=1; i>=0; --i)
		{
		const TUint64 digit=(TUint32)(aLo>>(32*i));
		TUint64 guess=rem/d1;
		TUint64 r=rem-guess*d1;
		while (guess>>32 || guess*d0>((r<<32)|digit))
			{
			--guess;					// at most twice
			r+=d1;
			if (r>>32)
				break;
			}
		rem=((rem<<32)|digit)-guess*aDiv;
		q=(q<<32)|guess;
		}
	aRem=rem;
	return q;
	}

static TInt Divide(SReal& a, const SReal& b)
	{
	a.iFlag=KExact;
	a.iSign^=b.iSign;
	if (a.IsSpecial() || b.IsSpecial())
		{
		if (a.IsNaN() || b.IsNaN())
			return PropagateNaN(a, b);
		if (a.IsSpecial())
			return b.IsSpecial() ? a.SetIndefinite() : KErrOverflow;
		a.SetZero(a.iSign);
		return KErrNone;
		}
	if (b.IsZero())
		{
		if (a.IsZero())
			return a.SetIndefinite();
		a.SetInfinite(a.iSign);
		return KErrDivideByZero;
		}
	if (a.IsZero())
		return KErrNone;
	TInt exp=a.iExp-b.iExp+KExpBias;
	TUint64 rem;
	TUint64 q;
	if (a.iMant<b.iMant)
		{
		--exp;
		q=Divide128(a.iMant, 0, b.iMant, rem);
		}
	else
		q=Divide128(a.iMant>>1, a.iMant<<63, b.iMant, rem);
	// Only whether the rest is below, at or above a half matters
	const TUint64 twice=b.iMant-rem;	// rem against this is 2*rem against the divisor
	const TUint64 rest=rem==0 ? 0 : rem<twice ? 1 : rem==twice ? KTopBit : KTopBit+1;
	return Round(a, ((TUint128)q<<64)|rest, exp, a.iSign);
	}

static TInt Modulo(SReal& a, const SReal& b)
	{
	if (a.IsSpecial() || b.IsSpecial())
		{
		if (a.IsNaN() || b.IsNaN())
			return PropagateNaN(a, b);
		return a.IsSpecial() ? a.SetIndefinite() : KErrNone;
		}
	if (b.IsZero())
		return a.SetIndefinite();
	TInt n=a.iExp-b.iExp;
	if (n<0)
		return KErrNone;
	if (n>=64)
		{
		a.SetZero(a.iSign);
		return KErrTotalLossOfPrecision;
		}
	TUint64 m=a.iMant;
	if (m>=b.iMant)
		m-=b.iMant;
	while (n--)
		{
		const TBool carry=(m&KTopBit)!=0;
		m<<=1;
		if (carry || m>=b.iMant)
			m-=b.iMant;
		}
	if (m==0)
		{
		a.SetZero(a.iSign);
		return KErrNone;
		}
	const TInt s=LeadingZeros(m);
	if (b.iExp-s<=0)
		{
		a.SetZero(a.iSign);
		return KErrUnderflow;
		}
	a.Set(m<<s, b.iExp-s, a.iSign);
	return KErrNone;
	}

/******************************************************************************
 * The class
 ******************************************************************************/

EXPORT_C TRealX::TRealX()
/**
Constructs a default extended precision object.

This sets the value to zero.
*/
	{
	SetZero();
	}

EXPORT_C TRealX::TRealX(TUint aExp, TUint aMantHi, TUint aMantLo)
/**
Constructs an extended precision object from an explicit exponent and
a 64 bit mantissa.

@param aExp    The exponent, in the upper 16 bits. Below it the flags, and the sign in bit 0.
@param aMantHi The high order 32 bits of the 64 bit mantissa
@param aMantLo The low order 32 bits of the 64 bit mantissa
*/
	{
	iMantLo=aMantLo;
	iMantHi=aMantHi;
	iSign=(TInt8)aExp;
	iFlag=(TUint8)(aExp>>8);
	iExp=(TUint16)(aExp>>16);
	}

EXPORT_C TInt TRealX::Set(TInt aInt)
/**
Gives this extended precision object a new value taken
from a signed integer.

@return KErrNone, always.
*/
	{
	return Set((TInt64)aInt);
	}

EXPORT_C TRealX::TRealX(TInt aInt)
	{
	Set(aInt);
	}

EXPORT_C TRealX& TRealX::operator=(TInt aInt)
	{
	Set(aInt);
	return *this;
	}

EXPORT_C TInt TRealX::Set(const TInt64& aInt)
/**
Gives this extended precision object a new value taken from
a 64 bit integer.

@return KErrNone, always.
*/
	{
	SReal r;
	FromInt64(r, aInt);
	r.Put(*this);
	return KErrNone;
	}

EXPORT_C TRealX::TRealX(const TInt64& aInt)
	{
	Set(aInt);
	}

EXPORT_C TRealX& TRealX::operator=(const TInt64& aInt)
	{
	Set(aInt);
	return *this;
	}

EXPORT_C TInt TRealX::Set(TUint aInt)
/**
Gives this extended precision object a new value taken from
an unsigned integer.

@return KErrNone, always.
*/
	{
	SReal r;
	FromUint64(r, aInt, 0);
	r.Put(*this);
	return KErrNone;
	}

EXPORT_C TRealX::TRealX(TUint aInt)
	{
	Set(aInt);
	}

EXPORT_C TRealX& TRealX::operator=(TUint aInt)
	{
	Set(aInt);
	return *this;
	}

EXPORT_C TInt TRealX::Set(TReal32 aReal)
/**
Gives this extended precision object a new value taken from
a single precision floating point number.

@return KErrNone, if a valid number;
        KErrOverflow, if the number is infinite;
        KErrArgument, if not a number.
*/
	{
	SReal r;
	const TInt err=FromReal32(r, aReal);
	r.Put(*this);
	return err;
	}

EXPORT_C TRealX::TRealX(TReal32 aReal)
	{
	Set(aReal);
	}

EXPORT_C TRealX& TRealX::operator=(TReal32 aReal)
	{
	Set(aReal);
	return *this;
	}

EXPORT_C TInt TRealX::Set(TReal64 aReal)
/**
Gives this extended precision object a new value taken from
a double precision floating point number.

@return KErrNone, if a valid number;
        KErrOverflow, if the number is infinite;
        KErrArgument, if not a number.
*/
	{
	SReal r;
	const TInt err=FromReal64(r, aReal);
	r.Put(*this);
	return err;
	}

EXPORT_C TRealX::TRealX(TReal64 aReal)
	{
	Set(aReal);
	}

EXPORT_C TRealX& TRealX::operator=(TReal64 aReal)
	{
	Set(aReal);
	return *this;
	}

EXPORT_C void TRealX::SetZero(TBool aNegative)
	{
	SReal r;
	r.SetZero(aNegative!=0);
	r.Put(*this);
	}

EXPORT_C void TRealX::SetNaN()
	{
	SReal r;
	r.SetIndefinite();
	r.Put(*this);
	}

EXPORT_C void TRealX::SetInfinite(TBool aNegative)
	{
	SReal r;
	r.SetInfinite(aNegative!=0);
	r.Put(*this);
	}

EXPORT_C TBool TRealX::IsZero() const
	{
	return iExp==0;
	}

EXPORT_C TBool TRealX::IsNaN() const
	{
	return SReal(*this).IsNaN();
	}

EXPORT_C TBool TRealX::IsInfinite() const
	{
	const SReal r(*this);
	return r.IsSpecial() && !r.IsNaN();
	}

EXPORT_C TBool TRealX::IsFinite() const
	{
	return iExp!=KExpInfinite;
	}

EXPORT_C TRealX::operator TInt() const
/**
Gets the extended precision value as a signed 32 bit integer value.

It rounds towards zero. Outside the range it gives the nearest limit, and 0 for a NaN.
*/
	{
	const SReal r(*this);
	const TInt n=KExpBias+31-r.iExp;
	if (n>31)
		return 0;
	if (n>0)
		{
		const TUint32 v=(TUint32)(r.iMant>>(32+n));
		return (TInt)(r.iSign ? 0-v : v);
		}
	if (r.IsNaN())
		return 0;
	return r.iSign ? KMinTInt : KMaxTInt;
	}

EXPORT_C TRealX::operator TUint() const
/**
Gets the extended precision value as an unsigned 32 bit integer value.

It rounds towards zero. Outside the range it gives the nearest limit, and 0 for a NaN.
*/
	{
	const SReal r(*this);
	const TInt n=KExpBias+31-r.iExp;
	if (n>31 || r.iSign || r.IsNaN())
		return 0;
	return n>=0 ? (TUint)(r.iMant>>(32+n)) : KMaxTUint;
	}

EXPORT_C TRealX::operator TInt64() const
/**
Gets the extended precision value as a 64 bit integer value.

It rounds towards zero. Outside the range it gives the nearest limit, and 0 for a NaN.
*/
	{
	const SReal r(*this);
	const TInt n=KExpBias+63-r.iExp;
	if (n>63)
		return 0;
	if (n>0)
		{
		const TUint64 v=r.iMant>>n;
		return (TInt64)(r.iSign ? 0-v : v);
		}
	if (r.IsNaN())
		return 0;
	return (TInt64)(r.iSign ? KTopBit : KTopBit-1);
	}

EXPORT_C TRealX::operator TReal32() const
	{
	TInt err;
	return ToReal32(*this, err);
	}

EXPORT_C TRealX::operator TReal64() const
	{
	TInt err;
	return ToReal64(*this, err);
	}

EXPORT_C TInt TRealX::GetTReal(TReal32& aVal) const
/**
Extracts the extended precision value as a single precision floating point value.

@return KErrNone, if the operation is successful;
        KErrOverflow, if the operation results in overflow;
        KErrUnderflow, if the operation results in underflow;
        KErrArgument, if it is not a number.
*/
	{
	TInt err;
	aVal=ToReal32(*this, err);
	return err;
	}

EXPORT_C TInt TRealX::GetTReal(TReal64& aVal) const
/**
Extracts the extended precision value as a double precision floating point value.

@return KErrNone, if the operation is successful;
        KErrOverflow, if the operation results in overflow;
        KErrUnderflow, if the operation results in underflow;
        KErrArgument, if it is not a number.
*/
	{
	TInt err;
	aVal=ToReal64(*this, err);
	return err;
	}

EXPORT_C TRealX TRealX::operator+() const
	{
	return *this;
	}

EXPORT_C TRealX TRealX::operator-() const
	{
	TRealX r=*this;
	r.iSign^=1;
	return r;
	}

EXPORT_C TRealX::TRealXOrder TRealX::Compare(const TRealX& aVal) const
	{
	const SReal a(*this);
	const SReal b(aVal);
	if (a.IsNaN() || b.IsNaN())
		return EUnordered;
	if (a.IsZero() && b.IsZero())
		return EEqual;
	if (a.IsZero())
		return b.iSign ? EGreaterThan : ELessThan;
	if (b.IsZero() || a.iSign!=b.iSign)
		return a.iSign ? ELessThan : EGreaterThan;
	if (a.iExp==b.iExp && a.iMant==b.iMant)
		return EEqual;
	const TBool larger=a.iExp!=b.iExp ? a.iExp>b.iExp : a.iMant>b.iMant;
	return (larger!=0)!=(a.iSign!=0) ? EGreaterThan : ELessThan;
	}

// Four functions for each operation.
#define REALX_OPERATION(aFunction, aName, aEqName, aOp, aIgnore)						\
EXPORT_C TInt TRealX::aEqName(const TRealX& aVal)										\
	{																					\
	SReal r(*this);																		\
	const TInt err=aFunction(r, aVal);													\
	r.Put(*this);																		\
	return err;																			\
	}																					\
EXPORT_C TInt TRealX::aName(TRealX& aResult, const TRealX& aVal) const					\
	{																					\
	SReal r(*this);																		\
	const TInt err=aFunction(r, aVal);													\
	r.Put(aResult);																		\
	return err;																			\
	}																					\
EXPORT_C const TRealX& TRealX::operator aOp##=(const TRealX& aVal)						\
	{																					\
	const TInt err=aEqName(aVal);														\
	if (err!=aIgnore)																	\
		Check(err);																		\
	return *this;																		\
	}																					\
EXPORT_C TRealX TRealX::operator aOp(const TRealX& aVal) const							\
	{																					\
	TRealX r;																			\
	const TInt err=aName(r, aVal);														\
	if (err!=aIgnore)																	\
		Check(err);																		\
	return r;																			\
	}

REALX_OPERATION(::Add, Add, AddEq, +, KErrNone)
REALX_OPERATION(::Subtract, Sub, SubEq, -, KErrNone)
REALX_OPERATION(::Multiply, Mult, MultEq, *, KErrNone)
REALX_OPERATION(::Divide, Div, DivEq, /, KErrNone)
REALX_OPERATION(::Modulo, Mod, ModEq, %, KErrTotalLossOfPrecision)

EXPORT_C TRealX& TRealX::operator++()
	{
	*this+=TRealX(1);
	return *this;
	}

EXPORT_C TRealX TRealX::operator++(TInt)
	{
	const TRealX old=*this;
	*this+=TRealX(1);
	return old;
	}

EXPORT_C TRealX& TRealX::operator--()
	{
	*this-=TRealX(1);
	return *this;
	}

EXPORT_C TRealX TRealX::operator--(TInt)
	{
	const TRealX old=*this;
	*this-=TRealX(1);
	return old;
	}
