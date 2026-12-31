// Copyright (c) 2026 RuqoomTech.
// All rights reserved.
// This component and the accompanying materials are made available
// under the terms of the License "Eclipse Public License v1.0"
// which accompanies this distribution, and is available
// at the URL "http://www.eclipse.org/legal/epl-v10.html".
//
// Description:
// e32\compsupp\aarch64\unwind.cpp
// Noon OS file, not Symbian's: finds the code that catches an exception. For each function on the
// stack the compiler wrote down where it keeps the registers of its caller (.eh_frame) and which
// of its calls have code for an exception (.gcc_except_table).
//
// Sources:
//  - DWARF 5, chapter 6.4, for the instructions of .eh_frame
//  - Linux Standard Base Core 5.0, chapter 10.6, for .eh_frame and .eh_frame_hdr
//  - DWARF for the Arm 64-bit Architecture (AADWARF64), for the numbers of the registers
//  - Itanium C++ ABI: Exception Handling, and LLVM's EHStreamer.cpp, for .gcc_except_table
//

#include "cppabi.h"
#include <e32svr.h>
#include <e32def_private.h>
#include <e32rom.h>

// How a value is written: DW_EH_PE_*, Linux Standard Base Core 5.0, chapter 10.5
enum
	{
	EAbsolute=0x00, EUleb128=0x01, EUdata2=0x02, EUdata4=0x03, EUdata8=0x04,
	ESleb128=0x09, ESdata2=0x0a, ESdata4=0x0b, ESdata8=0x0c, EFormatMask=0x0f,
	EPcRelative=0x10, EDataRelative=0x30, ERelativeMask=0x70, EIndirect=0x80, EOmitted=0xff
	};

// Registers in the tables: 0 to 30 are x0 to x30, 72 to 79 are d8 to d15
const TUint KRegX19=19;
const TUint KRegX30=30;
const TUint KRegSp=31;
const TUint KRegPc=32;
const TUint KRegD8=72;

const TInt KNotSaved=KMinTInt;
const TUint KSavedRegs=sizeof(TUnwindRegs)/sizeof(TUint64);

/** Reads the tables, which are not aligned. */
class TTable
	{
public:
	TTable(TLinAddr aAddress) : iAt((const TUint8*)aAddress) {}
	TLinAddr Address() const { return (TLinAddr)iAt; }
	TUint8 Byte() { return *iAt++; }
	TUint64 Number(TInt aSize);
	TUint64 Uleb();
	TInt64 Sleb();
	TLinAddr Encoded(TUint aEncoding, TLinAddr aData=0);
public:
	const TUint8* iAt;
	};

TUint64 TTable::Number(TInt aSize)
	{
	TUint64 value=0;
	for (TInt i=0; i<aSize; ++i)
		value|=(TUint64)Byte()<<(8*i);
	return value;
	}

TUint64 TTable::Uleb()
	{
	TUint64 value=0;
	TInt shift=0;
	TUint8 byte;
	do	{
		byte=Byte();
		value|=(TUint64)(byte&0x7f)<<shift;
		shift+=7;
		} while (byte&0x80);
	return value;
	}

TInt64 TTable::Sleb()
	{
	TUint64 value=0;
	TInt shift=0;
	TUint8 byte;
	do	{
		byte=Byte();
		value|=(TUint64)(byte&0x7f)<<shift;
		shift+=7;
		} while (byte&0x80);
	if ((byte&0x40) && shift<64)
		value|=~(TUint64)0<<shift;
	return (TInt64)value;
	}

TLinAddr TTable::Encoded(TUint aEncoding, TLinAddr aData)
	{
	const TLinAddr here=Address();
	TUint64 value;
	switch (aEncoding & EFormatMask)
		{
	case EAbsolute:
	case EUdata8:
	case ESdata8:	value=Number(8); break;
	case EUleb128:	value=Uleb(); break;
	case ESleb128:	value=(TUint64)Sleb(); break;
	case EUdata2:	value=Number(2); break;
	case ESdata2:	value=(TUint64)(TInt64)(TInt16)Number(2); break;
	case EUdata4:	value=Number(4); break;
	case ESdata4:	value=(TUint64)(TInt64)(TInt32)Number(4); break;
	default:		std::terminate(); return 0;
		}
	if (value==0)
		return 0;		// nothing, however it is written
	switch (aEncoding & ERelativeMask)
		{
	case 0:				break;
	case EPcRelative:	value+=here; break;
	case EDataRelative:	value+=aData; break;
	default:			std::terminate();
		}
	if (aEncoding & EIndirect)
		value=*(const TUint64*)value;
	return (TLinAddr)value;
	}

/** What the tables say about one function. */
struct TFunctionInfo
	{
	TLinAddr iStart;
	TLinAddr iHandlers;				// its part of .gcc_except_table, or 0
	TLinAddr iCommon, iCommonEnd;	// instructions that several functions share
	TLinAddr iOwn, iOwnEnd;
	TUint iCodeStep;
	TInt iDataStep;
	TUint iReturn;					// the register with the address it returns to
	TBool iSignal;					// it was entered by an exception of the processor
	};

/** Where a function keeps its caller's registers, while it is at one instruction. */
struct TFrameRow
	{
	TUint iCfaReg;					// this register plus iCfaOffset is the CFA:
	TInt iCfaOffset;				// the caller's stack pointer
	TInt iOffset[KSavedRegs];		// from the CFA, for each member of TUnwindRegs
	};

/** @return The place of a register in TUnwindRegs, or less than 0 */
static TInt RegIndex(TUint64 aReg)
	{
	if (aReg>=KRegX19 && aReg<=KRegX30)
		return (TInt)(aReg-KRegX19);
	if (aReg>=KRegD8 && aReg<KRegD8+8)
		return (TInt)(aReg-KRegD8+_FOFF(TUnwindRegs,iD)/8);
	if (aReg==KRegSp)
		return _FOFF(TUnwindRegs,iSp)/8;
	if (aReg==KRegPc)
		return _FOFF(TUnwindRegs,iPc)/8;
	return -1;
	}

/** Finds the tables of the program or DLL with the instruction at aPc. The ROM has a list of its own
programs. The kernel knows the others, but not all of the ROM's: the DLLs of the very first process.
@return NULL if there are none */
static const TExceptionDescriptor* FindImage(TLinAddr aPc)
	{
	const TRomHeader* const rom=(const TRomHeader*)UserSvr::RomHeaderAddress();
	const TRomExceptionSearchTable* const list=(const TRomExceptionSearchTable*)rom->iRomExceptionSearchTable;
	const TExceptionDescriptor* image;
	// After the last entry there is one more: the end of the last program
	if (list && aPc>=list->iEntries[0] && aPc<list->iEntries[list->iNumEntries])
		{
		TInt low=0;
		TInt high=list->iNumEntries;
		while (low<high)
			{
			const TInt middle=(low+high)>>1;
			if (list->iEntries[middle]<=aPc)
				low=middle+1;
			else
				high=middle;
			}
		const TRomImageHeader* const code=(const TRomImageHeader*)list->iEntries[low-1];
		image=(const TExceptionDescriptor*)code[-1].iExceptionDescriptor;
		}
	else
		image=(const TExceptionDescriptor*)UserSvr::ExceptionDescriptor(aPc);
	if (image && aPc>=image->iROSegmentBase && aPc<image->iROSegmentLimit)
		return image;
	return NULL;
	}

/** Finds the function with the instruction at aPc.
@return False if its program has no table for it: an exception cannot pass through it. */
static TBool FindFunction(TLinAddr aPc, TExceptionDescriptor& aImage, TFunctionInfo& aInfo)
	{
	if (aPc<aImage.iROSegmentBase || aPc>=aImage.iROSegmentLimit)
		{
		const TExceptionDescriptor* image=FindImage(aPc);
		if (!image)
			return EFalse;
		aImage=*image;
		}
	if (aImage.iExIdxBase==aImage.iExIdxLimit)
		return EFalse;

	// .eh_frame_hdr: a list of functions, sorted by address, for a search by halves
	TTable header(aImage.iExIdxBase);
	const TUint8 version=header.Byte();
	const TUint8 frameEncoding=header.Byte();
	const TUint8 countEncoding=header.Byte();
	const TUint8 listEncoding=header.Byte();
	if (version!=1 || listEncoding!=(EDataRelative|ESdata4))
		return EFalse;
	header.Encoded(frameEncoding);
	TUint high=(TUint)header.Encoded(countEncoding);
	TUint low=0;
	const TInt32* const list=(const TInt32*)header.Address();
	while (low<high)
		{
		const TUint middle=(low+high)>>1;
		if (aImage.iExIdxBase+list[2*middle]<=aPc)
			low=middle+1;
		else
			high=middle;
		}
	if (low==0)
		return EFalse;

	// Its entry in .eh_frame, and the one that it shares with others
	TTable own(aImage.iExIdxBase+list[2*low-1]);
	const TUint ownSize=(TUint)own.Number(4);
	aInfo.iOwnEnd=own.Address()+ownSize;
	const TLinAddr back=own.Address();
	TTable common(back-(TUint)own.Number(4));
	const TUint commonSize=(TUint)common.Number(4);
	aInfo.iCommonEnd=common.Address()+commonSize;
	common.Number(4);
	const TUint8 commonVersion=common.Byte();
	const char* letters=(const char*)common.Address();
	while (common.Byte())
		{}
	aInfo.iCodeStep=(TUint)common.Uleb();
	aInfo.iDataStep=(TInt)common.Sleb();
	aInfo.iReturn=commonVersion==1 ? common.Byte() : (TUint)common.Uleb();
	aInfo.iSignal=EFalse;
	TUint addressEncoding=EAbsolute;
	TUint handlersEncoding=EOmitted;
	const TBool hasSize=*letters=='z';
	if (hasSize)
		{
		const TUint size=(TUint)common.Uleb();
		aInfo.iCommon=common.Address()+size;
		while (*++letters)
			{
			if (*letters=='R')
				addressEncoding=common.Byte();
			else if (*letters=='L')
				handlersEncoding=common.Byte();
			else if (*letters=='S')
				aInfo.iSignal=ETrue;
			else if (*letters=='P')		// the function that reads .gcc_except_table: we have one
				{
				const TUint encoding=common.Byte();
				common.Encoded(encoding & ~EIndirect);
				}
			else
				return EFalse;
			}
		}
	else if (*letters)
		return EFalse;
	else
		aInfo.iCommon=common.Address();

	aInfo.iStart=own.Encoded(addressEncoding);
	const TLinAddr size=own.Encoded(addressEncoding & EFormatMask);
	if (aPc-aInfo.iStart>=size)
		return EFalse;			// between two functions
	aInfo.iHandlers=0;
	if (hasSize)
		{
		const TUint more=(TUint)own.Uleb();
		aInfo.iOwn=own.Address()+more;
		if (handlersEncoding!=EOmitted)
			aInfo.iHandlers=own.Encoded(handlersEncoding);
		}
	else
		aInfo.iOwn=own.Address();
	return ETrue;
	}

/** Follows the instructions of the table up to the one for aPc. */
static void RunFrameProgram(TLinAddr aAt, TLinAddr aEnd, const TFunctionInfo& aInfo, TLinAddr aPc,
							TFrameRow& aRow, const TFrameRow* aFirst)
	{
	TTable table(aAt);
	TLinAddr place=aInfo.iStart;
	TFrameRow saved=aRow;
	while (table.Address()<aEnd && place<=aPc)
		{
		const TUint op=table.Byte();
		const TUint low=op & 0x3f;
		TUint64 reg=low;
		TInt64 offset=0;
		switch (op & 0xc0)
			{
		case 0x40:		// DW_CFA_advance_loc
			place+=low*aInfo.iCodeStep;
			continue;
		case 0x80:		// DW_CFA_offset
			offset=(TInt64)table.Uleb()*aInfo.iDataStep;
			break;
		case 0xc0:		// DW_CFA_restore
			offset=KNotSaved;
			if (RegIndex(reg)>=0 && aFirst)
				offset=aFirst->iOffset[RegIndex(reg)];
			break;
		default:
			switch (op)
				{
			case 0x00:	// DW_CFA_nop
				continue;
			case 0x02:	// DW_CFA_advance_loc1
				place+=(TLinAddr)table.Number(1)*aInfo.iCodeStep;
				continue;
			case 0x03:	// DW_CFA_advance_loc2
				place+=(TLinAddr)table.Number(2)*aInfo.iCodeStep;
				continue;
			case 0x04:	// DW_CFA_advance_loc4
				place+=(TLinAddr)table.Number(4)*aInfo.iCodeStep;
				continue;
			case 0x05:	// DW_CFA_offset_extended
				reg=table.Uleb();
				offset=(TInt64)table.Uleb()*aInfo.iDataStep;
				break;
			case 0x11:	// DW_CFA_offset_extended_sf
				reg=table.Uleb();
				offset=table.Sleb()*aInfo.iDataStep;
				break;
			case 0x06:	// DW_CFA_restore_extended
				reg=table.Uleb();
				offset=KNotSaved;
				if (RegIndex(reg)>=0 && aFirst)
					offset=aFirst->iOffset[RegIndex(reg)];
				break;
			case 0x07:	// DW_CFA_undefined
			case 0x08:	// DW_CFA_same_value
				reg=table.Uleb();
				offset=KNotSaved;
				break;
			case 0x0a:	// DW_CFA_remember_state. Clang does not nest them
				saved=aRow;
				continue;
			case 0x0b:	// DW_CFA_restore_state
				aRow=saved;
				continue;
			case 0x0c:	// DW_CFA_def_cfa
				aRow.iCfaReg=(TUint)table.Uleb();
				aRow.iCfaOffset=(TInt)table.Uleb();
				continue;
			case 0x0d:	// DW_CFA_def_cfa_register
				aRow.iCfaReg=(TUint)table.Uleb();
				continue;
			case 0x0e:	// DW_CFA_def_cfa_offset
				aRow.iCfaOffset=(TInt)table.Uleb();
				continue;
			case 0x12:	// DW_CFA_def_cfa_sf
				aRow.iCfaReg=(TUint)table.Uleb();
				aRow.iCfaOffset=(TInt)table.Sleb()*aInfo.iDataStep;
				continue;
			case 0x13:	// DW_CFA_def_cfa_offset_sf
				aRow.iCfaOffset=(TInt)table.Sleb()*aInfo.iDataStep;
				continue;
			default:	// Clang has no reason to use the others for our code
				std::terminate();
				}
			}
		const TInt index=RegIndex(reg);
		if (index>=0)	// the others may change in a call, so nobody needs them
			aRow.iOffset[index]=(TInt)offset;
		}
	}

/** Turns the registers of a function into those of its caller. */
static void StepUp(const TFunctionInfo& aInfo, TLinAddr aPc, TUnwindRegs& aRegs)
	{
	TFrameRow first;
	first.iCfaReg=KRegSp;
	first.iCfaOffset=0;
	for (TUint i=0; i<KSavedRegs; ++i)
		first.iOffset[i]=KNotSaved;
	RunFrameProgram(aInfo.iCommon, aInfo.iCommonEnd, aInfo, aPc, first, NULL);
	TFrameRow row=first;
	RunFrameProgram(aInfo.iOwn, aInfo.iOwnEnd, aInfo, aPc, row, &first);

	TUint64* const regs=(TUint64*)&aRegs;
	const TInt cfaIndex=RegIndex(row.iCfaReg);
	const TInt returnIndex=RegIndex(aInfo.iReturn);
	if (cfaIndex<0 || returnIndex<0)
		std::terminate();
	const TUint64 cfa=regs[cfaIndex]+(TInt64)row.iCfaOffset;
	aRegs.iSp=cfa;
	for (TUint i=0; i<KSavedRegs; ++i)
		if (row.iOffset[i]!=KNotSaved)
			regs[i]=*(const TUint64*)(cfa+(TInt64)row.iOffset[i]);
	aRegs.iPc=regs[returnIndex];
	}

/** The type with this number, counted from the end of the function's list of types. */
static const std::type_info* TypeAt(TLinAddr aTypes, TUint aEncoding, TInt64 aNumber)
	{
	TInt size;
	switch (aEncoding & EFormatMask)
		{
	case EUdata2: case ESdata2: size=2; break;
	case EUdata4: case ESdata4: size=4; break;
	default: size=8;
		}
	TTable entry(aTypes-(TLinAddr)(aNumber*size));
	return (const std::type_info*)entry.Encoded(aEncoding);
	}

/** Looks for code that a function has for an exception at one of its calls.
@param	aSelector	which of its handlers it is, or 0 to destroy the function's objects
@return	The code, or 0 */
static TLinAddr FindHandler(const TFunctionInfo& aInfo, TLinAddr aPc, TThrown& aThrown, TInt& aSelector)
	{
	TTable table(aInfo.iHandlers);
	TLinAddr codeBase=aInfo.iStart;
	const TUint baseEncoding=table.Byte();
	if (baseEncoding!=EOmitted)
		codeBase=table.Encoded(baseEncoding);
	const TUint typeEncoding=table.Byte();
	TLinAddr types=0;
	if (typeEncoding!=EOmitted)
		{
		const TUint64 offset=table.Uleb();
		types=table.Address()+(TLinAddr)offset;
		}
	const TUint callEncoding=table.Byte();
	const TUint64 callSize=table.Uleb();
	const TLinAddr actions=table.Address()+(TLinAddr)callSize;

	while (table.Address()<actions)
		{
		const TLinAddr start=aInfo.iStart+table.Encoded(callEncoding);
		const TLinAddr size=table.Encoded(callEncoding);
		const TLinAddr code=table.Encoded(callEncoding);
		const TUint64 action=table.Uleb();
		if (aPc<start)
			break;
		if (aPc-start>=size)
			continue;
		if (!code)
			return 0;
		aSelector=0;
		if (!action)
			return codeBase+code;
		TBool cleanup=EFalse;
		TTable next(actions+(TLinAddr)action-1);
		FOREVER
			{
			const TInt64 filter=next.Sleb();
			const TLinAddr here=next.Address();
			const TInt64 step=next.Sleb();
			if (filter==0)
				cleanup=ETrue;
			else if (filter>0)
				{
				const std::type_info* type=TypeAt(types, typeEncoding, filter);
				TAny* object=&aThrown+1;
				if (!type || type->Catches(*aThrown.iType, object))	// no type: catch (...)
					{
					aThrown.iObject=object;
					aSelector=(TInt)filter;
					return codeBase+code;
					}
				}
			else
				{
				// "throw (A, B)": a list of the types that may leave the function
				TTable list(types-(TLinAddr)(filter+1));
				TBool allowed=EFalse;
				while (const TUint64 number=list.Uleb())
					{
					TAny* object=&aThrown+1;
					const std::type_info* type=TypeAt(types, typeEncoding, (TInt64)number);
					if (type && type->Catches(*aThrown.iType, object))
						allowed=ETrue;
					}
				if (!allowed)
					{
					aSelector=(TInt)filter;
					return codeBase+code;
					}
				}
			if (step==0)
				return cleanup ? codeBase+code : 0;
			next.iAt=(const TUint8*)(here+(TLinAddr)step);
			}
		}
	std::terminate();		// the compiler says that nothing can be thrown here
	return 0;
	}

extern "C" void UnwindTo(TThrown* aThrown, TUnwindRegs& aRegs)
	{
	TExceptionDescriptor image={0,0,0,0};
	TFunctionInfo info;
	TBool interrupted=EFalse;
	FOREVER
		{
		// After a call, iPc is the next instruction, which can belong to something else already
		const TLinAddr pc=(TLinAddr)aRegs.iPc-(interrupted ? 0 : 1);
		if (!FindFunction(pc, image, info))
			std::terminate();
		if (info.iHandlers)
			{
			TInt selector;
			const TLinAddr code=FindHandler(info, pc, *aThrown, selector);
			if (code)
				{
				aRegs.iPc=code;
				UnwindContinue(aThrown, selector, aRegs);
				}
			}
		StepUp(info, pc, aRegs);
		interrupted=info.iSignal;
		}
	}
