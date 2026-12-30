// Checks of Symbian's arrays (task 3.4): RArray<TInt>, RArray<TUint>, RPointerArray and RArray.
//
// It compiles common/array.cpp itself, as user code, because only user code can sort. The
// kernel's array.cpp is the same without the sorts. The heap below stands in for Symbian's.

#include "check.h"

#include <nk_priv.h>

#include "serial.h"

// Symbian's classes copy strings and cast functions in ways that -Wextra reports.
#pragma clang diagnostic ignored "-Wdeprecated-copy-with-user-provided-copy"
#pragma clang diagnostic ignored "-Wcast-function-type-mismatch"

#undef __KERNEL_MODE__
#undef _UNICODE                                 // the headers above read e32def.h in kernel mode, 8-bit
#define __E32_COMMON_H__                        // instead of common/common.h: what follows
#include <e32cmn.h>
#include <e32panic.h>

class User {
public:
    static TAny* ReAlloc(TAny* cell, TInt size) { return heap::ReAlloc(cell, size); }
    static void Free(TAny* cell) { heap::Free(cell); }
};
#define STD_CLASS User

static void Panic(TCdtPanic reason) {
    heap::Stop("array panic", reason);
}

#include "../../../../kernelhwsrv/kernel/eka/common/array.cpp"

// --- The stand-in heap ---------------------------------------------------------------
// Cells follow each other, and their room is used again only when all are free. A cell that
// grows always moves, and freed memory is overwritten, so that an old pointer shows up.
namespace heap {

int cells;
TInt bytes;
bool full;

namespace {

struct Header {
    TInt size;
    TInt unused[3];                             // the kernel's debug build writes the last two
};
constexpr TUint64 kGuard = 0x5AFE5AFE5AFE5AFE;  // after each cell

alignas(16) char arena[1024 * 1024];
TInt used;

Header* HeaderOf(void* cell) {
    return static_cast<Header*>(cell) - 1;
}

TInt Rounded(TInt size) {
    return (size + 15) & ~15;
}

TUint64* GuardOf(void* cell) {
    return reinterpret_cast<TUint64*>(static_cast<char*>(cell) + Rounded(HeaderOf(cell)->size));
}

void SetSize(void* cell, TInt size) {
    HeaderOf(cell)->size = size;
    *GuardOf(cell) = kGuard;
}

}  // namespace

void Stop(const char* why, TInt number) {
    virt::Print("Failed: ");
    virt::Print(why);
    virt::Print(": ");
    virt::PrintHex(static_cast<TUint32>(number));
    virt::PrintChar('\n');
    virt::PowerOff();
}

void* Alloc(TInt size) {
    if (size <= 0) {
        Stop("size asked of the heap", size);
    }
    const TInt room = static_cast<TInt>(sizeof(arena)) - used;
    if (full || size > room || Rounded(size) + 32 > room) {
        return nullptr;
    }
    char* cell = arena + used + sizeof(Header);
    used += Rounded(size) + 32;
    memset(cell, 0xAA, Rounded(size));
    SetSize(cell, size);
    ++cells;
    bytes += size;
    return cell;
}

void Free(void* cell) {
    if (cell == nullptr) {
        return;
    }
    if (*GuardOf(cell) != kGuard) {
        Stop("written past the end of a cell of size", HeaderOf(cell)->size);
    }
    bytes -= HeaderOf(cell)->size;
    memset(cell, 0xDD, Rounded(HeaderOf(cell)->size));
    if (--cells == 0) {
        used = 0;
    }
}

TInt Length(const void* cell) {
    return (static_cast<const Header*>(cell) - 1)->size;
}

void* ReAlloc(void* cell, TInt size) {
    if (cell == nullptr) {
        return Alloc(size);
    }
    const TInt old = HeaderOf(cell)->size;
    if (size > 0 && size <= old) {              // Symbian's heap never moves a cell to shrink it
        if (*GuardOf(cell) != kGuard) {
            Stop("written past the end of a cell of size", old);
        }
        bytes -= old - size;
        SetSize(cell, size);
        return cell;
    }
    void* bigger = Alloc(size);
    if (bigger != nullptr) {
        wordmove(bigger, cell, Rounded(old));
        Free(cell);
    }
    return bigger;
}

}  // namespace heap

void operator delete(TAny* cell) __NO_THROW {
    heap::Free(cell);
}

namespace {

unsigned Random() {
    static unsigned state = 34;
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

// --- One name for what each kind of array calls its functions ------------------------
template <class T>
struct Numbers {
    using Entry = T;
    using Array = RArray<T>;
    static constexpr TInt kEntrySize = 4;

    static Entry Any() {                        // often the same ones, and the smallest and largest
        static const unsigned kSome[] = {0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF};
        const unsigned r = Random();
        return static_cast<T>(r % 4 == 0 ? kSome[r / 4 % 5] : r % 4 == 1 ? r / 4 % 50 : r);
    }
    static TInt Insert(Array& a, Entry e) { return a.InsertInOrder(e); }
    static TInt InsertRepeat(Array& a, Entry e) { return a.InsertInOrderAllowRepeats(e); }
    static TInt Find(const Array& a, Entry e, TInt& at) { return a.FindInOrder(e, at); }
    static TInt Find(const Array& a, Entry e) { return a.FindInOrder(e); }
    static TInt Find(const Array& a, Entry e, TInt& at, TInt mode) {
        return a.SpecificFindInOrder(e, at, mode);
    }
    static void Sort(Array& a) { a.Sort(); }
};

// Addresses that share their low half, and others that share their high half.
struct Addresses {
    using Entry = char*;
    using Array = RPointerArray<char>;
    static constexpr TInt kEntrySize = 8;

    static Entry Any() {
        static const TUint64 kHigh[] = {0, 1ull << 32, 2ull << 32, 0xFFFFFFFFull << 32};
        static const TUint64 kLow[] = {0x1000, 0x7FFFFFF8, 0x80000000, 0xC8000010};
        const unsigned r = Random();
        const TUint64 low = r % 2 == 0 ? kLow[r / 8 % 4] : Random();
        return reinterpret_cast<char*>(kHigh[r / 2 % 4] | low);
    }
    static TInt Insert(Array& a, Entry e) { return a.InsertInAddressOrder(e); }
    static TInt InsertRepeat(Array& a, Entry e) { return a.InsertInAddressOrderAllowRepeats(e); }
    static TInt Find(const Array& a, Entry e, TInt& at) { return a.FindInAddressOrder(e, at); }
    static TInt Find(const Array& a, Entry e) { return a.FindInAddressOrder(e); }
    static TInt Find(const Array& a, Entry e, TInt& at, TInt mode) {
        return a.SpecificFindInAddressOrder(e, at, mode);
    }
    static void Sort(Array& a) { a.SortIntoAddressOrder(); }
};

// The signed half of RPointerArrayBase. RArray<TInt> used it until task 3.4, and it is still
// exported.
class SignedArray : public RPointerArrayBase {
public:
    explicit SignedArray(TInt granularity) : RPointerArrayBase(granularity) {}
    SignedArray(T_IntPtr* entries, TInt count)
        : RPointerArrayBase(reinterpret_cast<TAny**>(entries), count) {}
    using RPointerArrayBase::BinarySearchSigned;
    using RPointerArrayBase::Close;
    using RPointerArrayBase::Count;
    using RPointerArrayBase::FindIsqSigned;
    using RPointerArrayBase::HeapSortSigned;
    using RPointerArrayBase::InsertIsqSigned;
    TInt Append(T_IntPtr e) { return RPointerArrayBase::Append(reinterpret_cast<TAny*>(e)); }
    T_IntPtr operator[](TInt i) const { return reinterpret_cast<T_IntPtr>(At(i)); }
    const SignedArray& Array() const { return *this; }
};

struct SignedAddresses {
    using Entry = T_IntPtr;
    using Array = SignedArray;

    static Entry Any() { return reinterpret_cast<Entry>(Addresses::Any()); }
    static TInt Insert(Array& a, Entry e) { return a.InsertIsqSigned(e, EFalse); }
    static TInt InsertRepeat(Array& a, Entry e) { return a.InsertIsqSigned(e, ETrue); }
    static TInt Find(const Array& a, Entry e, TInt& at) { return a.BinarySearchSigned(e, at); }
    static TInt Find(const Array& a, Entry e) { return a.FindIsqSigned(e); }
    static TInt Find(const Array& a, Entry e, TInt& at, TInt mode) {
        return a.BinarySearchSigned(e, at, mode);
    }
    static void Sort(Array& a) { a.HeapSortSigned(); }
};

// --- The same operations on an array and on a plain list -----------------------------
constexpr int kMost = 200;

template <class Kind>
void TestOperations(typename Kind::Array& array) {
    using Entry = typename Kind::Entry;
    Entry list[kMost];
    int count = 0;
    bool same = true, found = true, sized = true;
    for (int step = 0; step < 3000; ++step) {
        const Entry entry = Kind::Any();
        const int at = static_cast<int>(Random() % unsigned(count + 1));
        switch (Random() % 8) {
        case 0:
        case 1:
        case 2:
            if (count < kMost) {
                same = same && array.Append(entry) == KErrNone;
                list[count++] = entry;
            }
            break;
        case 3:
            if (count < kMost) {
                same = same && array.Insert(entry, at) == KErrNone;
                for (int i = count++; i > at; --i) {
                    list[i] = list[i - 1];
                }
                list[at] = entry;
            }
            break;
        case 4:
        case 5:
            if (at < count) {
                array.Remove(at);
                --count;
                for (int i = at; i < count; ++i) {
                    list[i] = list[i + 1];
                }
            }
            break;
        case 6:
            if (at < count) {
                array[at] = entry;              // must not touch its neighbours
                list[at] = entry;
            }
            break;
        default:
            if (step % 3 == 0) {
                array.Compress();
                sized = sized && heap::bytes == count * Kind::kEntrySize;
            } else if (step % 3 == 1) {
                array.GranularCompress();
            } else {
                same = same && array.Reserve(count + 5) == KErrNone;
                sized = sized && heap::bytes >= (count + 5) * Kind::kEntrySize;
            }
        }
        same = same && array.Count() == count;
        TInt first = KErrNotFound, last = KErrNotFound;
        const Entry wanted = at < count ? list[at] : entry;
        for (int i = 0; i < count; ++i) {
            same = same && array[i] == list[i];
            if (list[i] == wanted) {
                first = first < 0 ? i : first;
                last = i;
            }
        }
        found = found && array.Find(wanted) == first && array.FindReverse(wanted) == last;
    }
    CHECK(same);
    CHECK(found);
    CHECK(sized);
    array.Reset();
    CHECK(array.Count() == 0 && heap::cells == 0);
    CHECK(array.Append(list[0]) == KErrNone && array[0] == list[0]);
    array.Close();
    CHECK(heap::cells == 0 && heap::bytes == 0);
}

template <class Kind>
void TestOrder(int size) {
    using Entry = typename Kind::Entry;
    typename Kind::Array sorted(64), once(64), repeats(64);
    Entry list[kMost];
    bool inserted = true;
    for (int i = 0; i < size; ++i) {
        list[i] = Kind::Any();
        sorted.Append(list[i]);
        const bool isNew = Kind::Find(once, list[i]) == KErrNotFound;
        inserted = inserted && Kind::InsertRepeat(repeats, list[i]) == KErrNone &&
                   Kind::Insert(once, list[i]) == (isNew ? KErrNone : KErrAlreadyExists);
    }
    CHECK(inserted);
    Kind::Sort(sorted);
    bool ordered = sorted.Count() == size && repeats.Count() == size;
    for (int i = 0; ordered && i < size; ++i) {
        ordered = sorted[i] == repeats[i] && (i == 0 || sorted[i - 1] <= sorted[i]);
    }
    CHECK(ordered);
    ordered = true;
    for (int i = 1; i < once.Count(); ++i) {
        ordered = ordered && once[i - 1] < once[i];
    }
    CHECK(ordered);

    bool found = true;
    for (int i = 0; i < 2 * size; ++i) {
        const Entry wanted = i < size ? list[i] : Kind::Any();
        TInt below = 0, equal = 0, at;
        for (int k = 0; k < size; ++k) {
            below += list[k] < wanted;
            equal += list[k] == wanted;
        }
        const TInt result = equal != 0 ? KErrNone : KErrNotFound;
        found = found && Kind::Find(sorted, wanted, at) == result && at >= below &&
                at <= below + equal;
        found = found && Kind::Find(sorted, wanted, at, EArrayFindMode_First) == result &&
                at == below;
        found = found && Kind::Find(sorted, wanted, at, EArrayFindMode_Last) == result &&
                at == below + equal;
    }
    CHECK(found);

    // An array over entries that belong to someone else.
    typename Kind::Array borrowed(list, size);
    Kind::Sort(borrowed);
    bool same = borrowed.Count() == size && borrowed.Array().Count() == size;
    for (int i = 0; i < size; ++i) {
        same = same && list[i] == sorted[i] && borrowed.Array()[i] == sorted[i];
    }
    CHECK(same);
    sorted.Close();
    once.Close();
    repeats.Close();
}

template <class Kind>
void TestOrders() {
    static const int kSizes[] = {1, 2, 3, 4, 7, 8, 9, 50, kMost};
    for (int size : kSizes) {
        TestOrder<Kind>(size);
    }
}

template <class Kind>
void TestKind() {
    typename Kind::Array byEight, bySteps(3), byHalf(2, 384);   // three ways to grow
    TestOperations<Kind>(byEight);
    TestOperations<Kind>(bySteps);
    TestOperations<Kind>(byHalf);
    TestOrders<Kind>();
    CHECK(heap::cells == 0);
}

// --- Limits --------------------------------------------------------------------------
void TestLimits() {
    // The heap takes a size as a TInt. More than that must be refused before asking it.
    RPointerArray<char> pointers(0x10000000);
    CHECK(pointers.Append(nullptr) == KErrNoMemory && pointers.Count() == 0);
    CHECK(pointers.Reserve(0x10000000) == KErrNoMemory);
    RArray<TInt> numbers(0x04000000);
    CHECK(numbers.Reserve(0x20000000) == KErrNoMemory);

    // Out of memory: nothing is added and nothing is lost.
    RArray<TInt> array(4);
    for (int i = 0; i < 4; ++i) {
        array.Append(i);
    }
    heap::full = true;
    CHECK(array.Append(4) == KErrNoMemory && array.Insert(4, 0) == KErrNoMemory);
    heap::full = false;
    CHECK(array.Count() == 4 && array[0] == 0 && array[3] == 3);
    array.Close();
}

// --- RArray of structures ------------------------------------------------------------
template <int kExtra>
struct Record {
    char* pointer;
    TInt key;
    TInt extra[kExtra];
};

bool aligned;

// Ties the key to the pointer, to see that an entry moves as a whole.
template <class R>
TInt Seal(const R& record) {
    return record.key ^ static_cast<TInt>(reinterpret_cast<TUintPtr>(record.pointer));
}

template <class R>
TInt ByPointer(const R& a, const R& b) {
    aligned = aligned && reinterpret_cast<TUintPtr>(&a) % alignof(R) == 0 &&
              reinterpret_cast<TUintPtr>(&b) % alignof(R) == 0;
    return a.pointer < b.pointer ? -1 : a.pointer > b.pointer;
}

template <class R>
void TestRecords() {
    RArray<R> array(64, _FOFF(R, key));
    for (int i = 0; i < 100; ++i) {
        R record;
        record.pointer = Addresses::Any();
        record.key = Numbers<TInt>::Any();
        record.extra[0] = Seal(record);
        array.Append(record);
    }
    aligned = true;
    for (int way = 0; way < 3; ++way) {
        if (way == 0) {
            array.SortSigned();
        } else if (way == 1) {
            array.SortUnsigned();
        } else {
            array.Sort(TLinearOrder<R>(ByPointer<R>));
        }
        bool ordered = array.Count() == 100, whole = true;
        for (int i = 0; i < 100; ++i) {
            const R& r = array[i];
            whole = whole && r.extra[0] == Seal(r);
            if (i > 0) {
                const R& before = array[i - 1];
                ordered = ordered && (way == 0   ? before.key <= r.key
                                      : way == 1 ? TUint(before.key) <= TUint(r.key)
                                                 : before.pointer <= r.pointer);
            }
        }
        CHECK(ordered);
        CHECK(whole);
    }
    CHECK(aligned);
    array.Close();
}

// Four-byte entries that are not numbers: the sort takes the short way (array.cpp).
void TestSmallRecords() {
    struct Small {
        TInt key;
    };
    RArray<Small> array;
    for (int i = 0; i < 100; ++i) {
        const Small small = {Numbers<TInt>::Any()};
        array.Append(small);
    }
    array.SortSigned();
    bool ordered = true;
    for (int i = 1; i < 100; ++i) {
        ordered = ordered && array[i - 1].key <= array[i].key;
    }
    CHECK(ordered);
    array.SortUnsigned();
    ordered = true;
    for (int i = 1; i < 100; ++i) {
        ordered = ordered && TUint(array[i - 1].key) <= TUint(array[i].key);
    }
    CHECK(ordered);
    array.Close();
}

}  // namespace

void TestArrays() {
    TestKind<Numbers<TInt>>();
    TestKind<Numbers<TUint>>();
    TestKind<Addresses>();
    TestOrders<SignedAddresses>();
    TestLimits();
    TestRecords<Record<1>>();
    TestRecords<Record<3>>();
    TestSmallRecords();
    CHECK(heap::cells == 0 && heap::bytes == 0);
}
