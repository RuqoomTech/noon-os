// Copyright (c) 2007-2009 Nokia Corporation and/or its subsidiary(-ies).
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
// e32test\nkernsa\fastbuf.cpp
// 
//

#include <nktest/nkutils.h>

template <class T>
class WaitFreePipe
	{
public:
	static WaitFreePipe<T>* New(TInt aSize);
	~WaitFreePipe();
	void InitReader();
	void InitWriter();
	void Read(T& aOut);
	TInt Write(const T& aIn);
	inline TUint32 Waits() {return iWaits;}
	inline void ResetWaits() {iWaits = 0;}
private:
	WaitFreePipe();
private:
	T* volatile iWrite;
	T* volatile iRead;
	T* iBase;
	T* iEnd;
	NRequestStatus* volatile iStat;
	NThread* iReader;
	volatile TUint32 iWaits;
	};

template <class T>
WaitFreePipe<T>::WaitFreePipe()
	:	iStat(0),
		iReader(0),
		iWaits(0)
	{
	}

template <class T>
WaitFreePipe<T>::~WaitFreePipe()
	{
	free(iBase);
	}

template <class T>
WaitFreePipe<T>* WaitFreePipe<T>::New(TInt aSize)
	{
	WaitFreePipe<T>* p = new WaitFreePipe<T>;
	if (!p)
		return 0;
	p->iBase = (T*)malloc(aSize * sizeof(T));
	if (!p->iBase)
		{
		delete p;
		return 0;
		}
	p->iEnd = p->iBase + aSize;
	p->iWrite = p->iBase;
	p->iRead = p->iBase;
	return p;
	}

template <class T>
void WaitFreePipe<T>::InitWriter()
	{
	}

template <class T>
void WaitFreePipe<T>::InitReader()
	{
	iReader = NKern::CurrentThread();
	}

template <class T>
void WaitFreePipe<T>::Read(T& aOut)
	{
	while (iRead == iWrite)
		{
		NRequestStatus s;
		s = KRequestPending;
		// make sure set to KRequestPending is seen before iStat write
		__e32_atomic_store_ord_ptr(&iStat, &s);
		// make sure writer sees our request status before we check for buffer empty again
		if (iRead != iWrite)
			RequestComplete(iReader, (NRequestStatus*&)iStat, 0);
		WaitForRequest(s);
		++iWaits;
		}
	aOut = *iRead;
	T* new_read = iRead + 1;
	if (new_read == iEnd)
		new_read = iBase;
	// make sure read of data value is observed before update of read pointer
	__e32_atomic_store_rel_ptr(&iRead, new_read);
	}

template <class T>
TInt WaitFreePipe<T>::Write(const T& aIn)
	{
	T* new_write = iWrite + 1;
	if (new_write == iEnd)
		new_write = iBase;
	if (new_write == iRead)
		return KErrOverflow;	// buffer full
	*iWrite = aIn;
	// make sure data is seen before updated write pointer
	__e32_atomic_store_ord_ptr(&iWrite, new_write);
	if (iStat)
		RequestComplete(iReader, (NRequestStatus*&)iStat, 0);
	return KErrNone;
	}


// NOON: with one core, the threads take turns by timeslice, or a writer that finds the pipe full
// would never let the reader run. The pipe is small, so that it does fill in one timeslice.
#ifdef __SMP__	// NOON:
const TInt KPipeSize = 1024;	// NOON:
const TInt KPipeTimeslice = -1;	// NOON:
const TUint32 KPipeMeasure = 131072;	// NOON:
const TUint32 KPipeWrites = 0x01000000u;	// NOON:
#else	// NOON:
const TInt KPipeSize = 32;	// NOON:
const TInt KPipeTimeslice = 1;	// NOON:
const TUint32 KPipeMeasure = 4096;	// NOON:
const TUint32 KPipeWrites = 65536;	// NOON:
#endif	// NOON:

struct SPipeTest
	{
	WaitFreePipe<TUint32>* iPipe;
	TUint64 iTotalWrites;
	TUint64 iTotalReads;
	volatile TUint32 iWrites;
	volatile TUint32 iReads;
	TUint32 iMeasure;
	volatile TUint32 iReadTime;
	volatile TUint32 iWriteTime;
	volatile TBool iStop;
	TUint32 iFull;	// NOON: how often the writer found the pipe full
	TUint32 iWaited;	// NOON: how often the reader found it empty
	};

void PipeWriterThread(TAny* aPtr)
	{
	SPipeTest& a = *(SPipeTest*)aPtr;
	a.iPipe->InitWriter();
	TUint32 seed[2] = {1,0};
	TUint32 seqs[2] = {3,0};
	TInt r;
	while (!a.iStop)
		{
		TUint32 x = random(seqs);
		do	{
			r = a.iPipe->Write(x);
			if (r != KErrNone)
				{	// NOON:
				++a.iFull;	// NOON:
				fcfspin(2*a.iWriteTime);
				}	// NOON:
			} while (r != KErrNone);
		++a.iTotalWrites;
		++a.iWrites;
		while (a.iWrites>=a.iMeasure)
			{}
		TUint32 time = random(seed) % a.iWriteTime;
		fcfspin(time);
		}
	a.iPipe->Write(random(seqs));	// NOON: a reader that still waits would wait for ever
	}

void PipeReaderThread(TAny* aPtr)
	{
	SPipeTest& a = *(SPipeTest*)aPtr;
	TUint32 seed[2] = {2,0};
	TUint32 seqs[2] = {3,0};
	a.iPipe->InitReader();
	a.iPipe->ResetWaits();
	while (!a.iStop)
		{
		TUint32 x = random(seqs);
		TUint32 y;
		a.iPipe->Read(y);
		TEST_RESULT(x==y, "Wrong value");
		++a.iTotalReads;
		++a.iReads;
		if (a.iReads < a.iMeasure)
			{
			TUint32 time = random(seed) % a.iReadTime;
			fcfspin(time);
			continue;
			}
		TUint32 w = a.iPipe->Waits();
		a.iWaited += w;	// NOON:
		TUint32 wr = (w<<4)/a.iMeasure;
		TEST_PRINT3("%d waits out of %d (wr=%d)", w, a.iMeasure, wr);
		TUint32 rt = a.iReadTime;
		TUint32 wt = a.iWriteTime;
		switch (wr)
			{
			case 0:
				a.iReadTime = rt>>1;
				a.iWriteTime = wt<<1;
				break;
			case 1:
			case 2:
			case 3:
				a.iReadTime = rt - (rt>>2);
				a.iWriteTime = wt + (wt>>2);
				break;
			case 4:
			case 5:
			case 6:
				a.iReadTime = rt - (rt>>3);
				a.iWriteTime = wt + (wt>>3);
				break;
			case 7:
			case 8:
				// ok
				break;
			case 9:
			case 10:
			case 11:
				a.iReadTime = rt - (rt>>3);
				a.iWriteTime = wt + (wt>>3);
				break;
			case 12:
			case 13:
			case 14:
				a.iReadTime = rt + (rt>>2);
				a.iWriteTime = wt - (wt>>2);
				break;
			case 15:
			case 16:
				a.iReadTime = rt<<1;
				a.iWriteTime = wt>>1;
				break;
			}
		TEST_PRINT4("RT: %d->%d WT: %d->%d", rt, a.iReadTime, wt, a.iWriteTime);
		a.iPipe->ResetWaits();
		a.iReads = 0;
		a.iWrites = 0;
		}
	}

void DoPipeTest()
	{
	TEST_PRINT("Testing wait-free pipe...");	// NOON:
	SPipeTest a;
	memclr(&a, sizeof(a));
	a.iPipe = WaitFreePipe<TUint32>::New(KPipeSize);	// NOON: was 1024
	TEST_OOM(a.iPipe);
	a.iMeasure = KPipeMeasure;	// NOON: was 131072
	a.iReadTime = 1024;
	a.iWriteTime = 1024;

	NFastSemaphore exitSem(0);
	NThread* reader = CreateThreadSignalOnExit("Reader", &PipeReaderThread, 11, &a, 0, KPipeTimeslice, &exitSem, 0);	// NOON: was -1
	TEST_OOM(reader);
	NThread* writer = CreateThreadSignalOnExit("Writer", &PipeWriterThread, 11, &a, 0, KPipeTimeslice, &exitSem, 1);	// NOON: was -1
	TEST_OOM(writer);

	while (a.iTotalWrites < KPipeWrites)	// NOON: was 0x01000000u
		NKern::Sleep(100);	// NOON: was 1000
	a.iStop = TRUE;

	NKern::FSWait(&exitSem);
	NKern::FSWait(&exitSem);
	TEST_PRINT3("%d values read, %d waits for data, %d times full", (TInt)a.iTotalReads, a.iWaited, a.iFull);	// NOON:
#ifndef __SMP__	// NOON:
	TEST_RESULT(a.iWaited > 0 && a.iFull > 0, "Pipe never empty or never full");	// NOON:
#endif	// NOON:
	delete a.iPipe;	// NOON: it was never freed
	}

void TestWaitFreePipe()
	{
	DoPipeTest();
	}


