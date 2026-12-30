// Checks of Symbian's text formatting (task 3.6b), euser/us_des.cpp: every format letter, in 8-bit
// and 16-bit text, with arguments in registers, on the stack, and asked for out of order.
//
// Turning a real number into text is for Phase 4 or 5. The stand-ins at the end write its bits instead,
// which shows that the right value arrived.

#include "text.h"

#include <e32math.h>
#include <e32panic.h>

namespace {

template <class W, class... Arguments>
bool Gives(const char* expected, const char* format, Arguments... arguments) {
    typename W::Long text;
    text.Format(Text<W, 200>(format), arguments...);
    return Same(text, expected);
}

template <class W>
void TestLetters() {
    const Text<W> text("abc");
    const typename W::Char* const plain = text.Ptr();
    const typename W::Des* const des = &text;
    CHECK(Gives<W>("5 -7 ff FF 17 101", "%d %i %x %X %o %b", 5, -7, 255, 255, 15, 5));
    CHECK(Gives<W>("5 -7 9 17 101", "%D %I %U %O %B", 5, -7, 9, 15, 5));
    CHECK(Gives<W>("4294967289 -2147483648 fffffff9", "%u %d %x", -7, KMinTInt, -7));
    constexpr TInt64 kBig = static_cast<TInt64>(0x8000000A00000001);
    CHECK(Gives<W>("-9223371993905102847 -5 6", "%Ld %Li %LI", kBig, -5ll, 6ll));
    CHECK(Gives<W>("9223372079804448769 7", "%Lu %LU", kBig, 7ll));
    CHECK(Gives<W>("8000000a00000001 8000000A00000001", "%Lx %LX", kBig, kBig));
    CHECK(Gives<W>("1000000000500000000001 11", "%Lo %LO", kBig, 9ll));
    CHECK(Gives<W>("1000000000000000000000000000101000000000000000000000000000000001 11", "%Lb %LB",
                   kBig, 3ll));
    CHECK(Gives<W>("xyz", "%c%C%c", 'x', 'y', TChar('z')));
    CHECK(Gives<W>("abc abc", "%S %s", des, plain));
    CHECK(Gives<W>("100% %d", "%d%% %%d", 100));
    CHECK(Gives<W>("   |", "%3p%p|"));

    // The four letters that put a number's bytes into the text.
    typename W::Buf bytes;
    bytes.Format(Text<W>("%W%M%w%m"), 0x64636261, 0x64636261, 0x6261, 0x6261);
    const TPtrC8 seen(reinterpret_cast<const TUint8*>(bytes.Ptr()), bytes.Size());
    CHECK(Same(seen, "abcddcbaabba"));
}

template <class W>
void TestWidths() {
    const Text<W> text("abc");
    const typename W::Char* const plain = text.Ptr();
    const typename W::Des* const des = &text;
    CHECK(Gives<W>("    5|00005|    5", "%5d|%05d|% 5d", 5, 5, 5));
    CHECK(Gives<W>("5    |5xxxx|xxxx5|__5__", "%-5d|%-x5d|%+x5d|%=_5d", 5, 5, 5, 5));
    CHECK(Gives<W>("ab|ab|a|ab", "%2S|%.2S|%.1s|%.2s", des, des, plain, plain));
    CHECK(Gives<W>("  abc|abc..", "%5S|%-.5s", des, plain));
    // A star takes the fill character, the width or the precision from the arguments.
    CHECK(Gives<W>("   7|  ab|xx7|yab", "%*d|%*.*S|%+**d|%+**.*s", 4, 7, 4, 2, des, 'x', 3, 7,
                   'y', 3, 2, plain));
}

// The value's bits, the letter and the number of decimals: see the stand-ins.
#define ONE "3ff0000000000000"
#define TWO "4000000000000000"

constexpr TUint kExponent = 0x7E57;             // a mark, to see that this part arrives too

// Not global objects: their constructors would run before the floating-point registers are on.
TRealX One() { return TRealX(kExponent, 0x3FF00000, 0); }
TRealX Two() { return TRealX(kExponent, 0x40000000, 0); }

template <class W>
void TestReals() {
    CHECK(Gives<W>(ONE "f6 " TWO "f3", "%f %.3f", 1.0, 2.0));
    CHECK(Gives<W>(ONE "e6 " TWO "e3", "%e %.3e", 1.0, 2.0));
    CHECK(Gives<W>(ONE "g6 " TWO "g3", "%g %.3g", 1.0, 2.0));
    CHECK(Gives<W>(ONE "f6 " TWO "e3 " ONE "g6", "%F %.3E %G", One(), Two(), One()));
    CHECK(Gives<W>("  " ONE "f6|" ONE "f2", "%20f|%.*f", 1.0, 2, 1.0));
}

// Six arguments fit in the general registers, after the text and the format, and eight in the
// ones for real numbers. The rest are on the stack.
template <class W>
void TestManyArguments() {
    const Text<W> text("abc");
    const typename W::Des* const des = &text;
    constexpr TInt64 kBig = 0x123456789ABCDEF0;
    CHECK(Gives<W>("1 2 3 4 5 6 7 8 9 10 11 12", "%d %d %d %d %d %d %d %d %d %d %d %d",
                   1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12));
    CHECK(Gives<W>("1 123456789abcdef0 abc 4 5 6 123456789abcdef0 abc 9", "%d %Lx %S %d %d %d %Lx %S %d",
                   1, kBig, des, 4, 5, 6, kBig, des, 9));
    CHECK(Gives<W>(ONE "f0 1 " TWO "f0 2 " ONE "f0", "%.0f %d %.0f %d %.0f", 1.0, 1, 2.0, 2, 1.0));
    CHECK(Gives<W>(ONE "f0" ONE "f0" ONE "f0" ONE "f0" ONE "f0" ONE "f0" ONE "f0" ONE "f0"
                   TWO "f0 5 " ONE "f0", "%.0f%.0f%.0f%.0f%.0f%.0f%.0f%.0f%.0f %d %.0f",
                   1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 2.0, 5, 1.0));
    // A TRealX needs two registers. With only one left it goes on the stack, and so does the rest.
    CHECK(Gives<W>("1 2 3 " ONE "f0 6", "%d %d %d %.0F %d", 1, 2, 3, One(), 6));
    CHECK(Gives<W>("1 2 3 4 5 " TWO "f0 7", "%d %d %d %d %d %.0F %d", 1, 2, 3, 4, 5, Two(), 7));
    // Forty is the most.
    CHECK(Gives<W>("1234567890123456789012345678901234567890",
                   "%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d%d",
                   1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0,
                   1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0));
}

// "%$2$d" is the second argument. The text is then made in a second pass over the format.
template <class W>
void TestOrder() {
    const Text<W> text("abc");
    const typename W::Des* const des = &text;
    constexpr TInt64 kBig = 0x123456789ABCDEF0;
    CHECK(Gives<W>("1 2", "%$1$d %$2$d", 1, 2));
    CHECK(Gives<W>("2 1", "%$2$d %$1$d", 1, 2));
    CHECK(Gives<W>("1 3 2", "%d %$3$d %$2$d", 1, 2, 3));
    CHECK(Gives<W>("2 1 3 4%", "%$2$d %$1$d %d %d%%", 1, 2, 3, 4));
    CHECK(Gives<W>("10 9 8 7 6 5 4 3 2 1",
                   "%$10$d %$9$d %$8$d %$7$d %$6$d %$5$d %$4$d %$3$d %$2$d %$1$d",
                   1, 2, 3, 4, 5, 6, 7, 8, 9, 10));
    // The last is asked for first, so one argument of each kind is stepped over.
    CHECK(Gives<W>("6 " TWO "f0 " ONE "f0 abc 123456789abcdef0 1",
                   "%$6$d %$5$.0F %$4$.0f %$3$S %$2$Lx %$1$d", 1, kBig, des, 1.0, Two(), 6));
    // The third is in its place, but it cannot be read before the first two are known.
    CHECK(Gives<W>("2 1 abc", "%$2$d %$1$d %S", 1, 2, des));
    // Stars belong to their own directive.
    CHECK(Gives<W>("...ab|zzz7|8", "%$2$+**.*S|%$1$+**d|%d", 'z', 4, 7, '.', 5, 2, des, 8));
    CHECK(Gives<W>("7   " ONE "f2", "%$2$d %$1$*.*f", 20, 2, 1.0, 7));
}

struct Overflow8 : TDes8Overflow {
    void Overflow(TDes8&) override { ++calls; }
    TInt calls = 0;
};
struct Overflow16 : TDes16Overflow {
    void Overflow(TDes16&) override { ++calls; }
    TInt calls = 0;
};

template <class W>
void FormatFromList(typename W::Long& text, const typename W::Des* format, ...) {
    VA_LIST list;
    VA_START(list, format);
    text.FormatList(*format, list);
    VA_END(list);
}

template <class W, class Handler>
void TestAppending() {
    typename W::Long text;
    const Text<W> format("%d,%S"), des("abc");
    FormatFromList<W>(text, &format, 12, &des);
    CHECK(Same(text, "12,abc"));
    text.AppendFormat(Text<W>(" %$2$d%$1$d"), 1, 2);
    CHECK(Same(text, "12,abc 21"));             // a second pass keeps what was there

    // Too long: the handler is told, and the text keeps what fitted.
    Handler handler;
    typename W::Buf buf;
    typename W::Ptr small(const_cast<typename W::Char*>(buf.Ptr()), 0, 6);
    small.AppendFormat(Text<W>("%d %d"), &handler, 123, 45);
    CHECK(Same(small, "123 45") && handler.calls == 0);
    small.Zero();
    small.AppendFormat(Text<W>("%d %d"), &handler, 123, 456);
    CHECK(Same(small, "123 ") && handler.calls == 1);
    small.Zero();
    small.AppendFormat(Text<W>("%$2$d %$1$d"), &handler, 123, 456);
    CHECK(Same(small, "456 ") && handler.calls == 2);
    small.Zero();
    small.AppendFormat(Text<W>("%dxy%%"), &handler, 1234);
    CHECK(Same(small, "1234xy") && handler.calls == 3);
}

template <class W>
void TestMistakes(TInt badFormat) {
    CHECK(PanicOf([] { Gives<W>("", "%y", 1); }) == badFormat);
    CHECK(PanicOf([] { Gives<W>("", "%$1d", 1); }) == badFormat);
    CHECK(PanicOf([] { Gives<W>("", "%$1$d%$1$d", 1, 2); }) == EFormatDirectiveAlreadySet2);
    // The second argument is never used, so its kind is not known.
    CHECK(PanicOf([] { Gives<W>("", "%$3$d %$1$d", 1, 2, 3); }) == EFormatDirectiveNotYetSet);
}

TUint64 BitsOf(TReal value) {
    TUint64 bits;
    static_assert(sizeof bits == sizeof value);
    Mem::Copy(&bits, &value, sizeof bits);
    return bits;
}

template <class Des>
TInt PutReal(Des& des, TReal value, const TRealFormat& format) {
    const TInt type = format.iType & ~KAllowThreeDigitExp;
    des.Num(BitsOf(value), EHex);
    des.Append(type == KRealFormatFixed ? 'f' : type == KRealFormatExponent ? 'e'
               : type == KRealFormatGeneral ? 'g' : '?');
    des.AppendNum(static_cast<TInt64>(format.iPlaces));
    return des.Length();
}

}  // namespace

void TestFormat() {
    TestLetters<Narrow>();
    TestLetters<Wide>();
    TestWidths<Narrow>();
    TestWidths<Wide>();
    TestReals<Narrow>();
    TestReals<Wide>();
    TestManyArguments<Narrow>();
    TestManyArguments<Wide>();
    TestOrder<Narrow>();
    TestOrder<Wide>();
    TestAppending<Narrow, Overflow8>();
    TestAppending<Wide, Overflow16>();
    TestMistakes<Narrow>(ETDes8BadFormatDescriptor);
    TestMistakes<Wide>(ETDes16BadFormatDescriptor);
}

// --- Stand-ins for the user library's real numbers (Phase 4 or 5) --------------------
TInt TDes8::Num(TReal value, const TRealFormat& format) {
    return PutReal(*this, value, format);
}

TInt TDes16::Num(TReal value, const TRealFormat& format) {
    return PutReal(*this, value, format);
}

TRealFormat::TRealFormat(TInt width, TInt places)
    : iType(KRealFormatFixed), iWidth(width), iPlaces(places), iPoint('.'), iTriad(','), iTriLen(1) {}

TRealX::TRealX(TInt value) : iMantLo(static_cast<TUint32>(value)), iMantHi(0), iSign(0), iFlag(0), iExp(0) {}

// For the test a TRealX holds the two halves of a TReal's bits.
TRealX::TRealX(TUint exponent, TUint high, TUint low)
    : iMantLo(low), iMantHi(high), iSign(0), iFlag(0), iExp(static_cast<TUint16>(exponent)) {}

TRealX::operator TReal() const {
    const TUint64 bits = static_cast<TUint64>(iMantHi) << 32 | iMantLo;
    CHECK(iExp == kExponent);
    TReal value;
    Mem::Copy(&value, &bits, sizeof value);
    return value;
}
