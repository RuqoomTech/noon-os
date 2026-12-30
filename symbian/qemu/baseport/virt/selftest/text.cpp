// Checks of Symbian's text classes, 8-bit and 16-bit (task 3.6a): descriptors, TLex, and the
// headers all user code includes. text.mmp builds this file and Symbian's own as user code.
//
// The stand-ins at the end take the place of what the user library cannot offer yet: the heap
// (task 3.7), and the functions that need system calls (task 3.9).

#include "check.h"

#include <e32base.h>
#include <e32panic.h>
#include <u32std.h>
#include <unicode.h>

namespace {

TInt caught;                                    // the first panic since Catch()
bool catching;

// Runs code that must panic, and says with what. The stand-in for Panic returns, so the code
// must do no harm afterwards.
template <class Code>
TInt PanicOf(Code code) {
    caught = 0;
    catching = true;
    code();
    catching = false;
    return caught;
}

void Caught(const char* what, TInt reason) {
    if (!catching) {
        heap::Stop(what, reason);
    }
    if (caught == 0) {
        caught = reason;
    }
}

// The names of each width, so that one test does both.
struct Narrow {
    using Char = TUint8;
    using Des = TDesC8;
    using PtrC = TPtrC8;
    using Ptr = TPtr8;
    using Buf = TBuf8<70>;
    using HBuf = HBufC8;
    using Lex = TLex8;
    using Mark = TLexMark8;
};
struct Wide {
    using Char = TUint16;
    using Des = TDesC16;
    using PtrC = TPtrC16;
    using Ptr = TPtr16;
    using Buf = TBuf16<70>;
    using HBuf = HBufC16;
    using Lex = TLex16;
    using Mark = TLexMark16;
};

// Plain C++ comparison: Symbian's own is among the things under test.
bool Same(const TDesC8& a, const char* b) {
    TInt i = 0;
    while (i < a.Length() && b[i] != 0 && a.Ptr()[i] == static_cast<TUint8>(b[i])) {
        ++i;
    }
    return i == a.Length() && b[i] == 0;
}

template <class Text>
bool Same(const TDesC16& a, const Text* b) {
    TInt i = 0;
    while (i < a.Length() && b[i] != 0 && a.Ptr()[i] == static_cast<TUint16>(b[i])) {
        ++i;
    }
    return i == a.Length() && b[i] == 0;
}

// A text of either width, from a literal.
template <class W>
class Text : public W::PtrC {
public:
    explicit Text(const char* from) {
        TInt length = 0;
        for (; from[length] != 0; ++length) {
            text[length] = static_cast<typename W::Char>(from[length]);
        }
        text[length] = 0;
        this->Set(text, length);
    }

private:
    typename W::Char text[60];
};

template <class W>
void TestSearch() {
    const Text<W> text("Hello, World. Hello");
    CHECK(text.Find(Text<W>("World")) == 7);
    CHECK(text.Find(Text<W>("Hello")) == 0);
    CHECK(text.Find(Text<W>("ello.")) == KErrNotFound);
    CHECK(text.Find(Text<W>("o")) == 4);
    CHECK(text.FindF(Text<W>("wORLD")) == 7);
    CHECK(text.FindF(Text<W>("worlds")) == KErrNotFound);
    CHECK(text.Locate('o') == 4 && text.Locate('H') == 0 && text.Locate('x') == KErrNotFound);
    CHECK(text.LocateF('w') == 7 && text.LocateF('h') == 0 && text.LocateF('x') == KErrNotFound);
    CHECK(text.LocateReverse('H') == 14 && text.LocateReverse('W') == 7);
    CHECK(text.LocateReverse('o') == 18 && text.LocateReverse('x') == KErrNotFound);
    CHECK(text.LocateReverseF('h') == 14 && text.LocateReverseF('w') == 7);
    CHECK(text.LocateReverseF('x') == KErrNotFound);

    const Text<W> abcd("abcd");
    const struct { const char* pattern; TInt place; } kMatches[] = {
        {"abcd", 0}, {"a*", 0}, {"*", 0}, {"*cd", 2}, {"*c*", 2}, {"*?", 3}, {"*??", 2},
        {"*b?d", 1}, {"?b*", 0}, {"*bd", KErrNotFound}, {"abc", KErrNotFound}, {"*x*", KErrNotFound},
    };
    for (const auto& match : kMatches) {
        CHECK(abcd.Match(Text<W>(match.pattern)) == match.place);
        CHECK(Text<W>("ABCD").MatchF(Text<W>(match.pattern)) == match.place);
    }
    CHECK(abcd.Match(Text<W>("*C*")) == KErrNotFound);
    CHECK(abcd.MatchF(Text<W>("*C?")) == 2 && abcd.MatchF(Text<W>("ABCD")) == 0);
    CHECK(abcd.Find(Text<W>("")) == 0 && abcd.FindF(Text<W>("")) == 0);
}

template <class W>
void TestEditing() {
    typename W::Buf buf(Text<W>("  one   two  "));
    buf.TrimLeft();
    CHECK(Same(buf, "one   two  "));
    buf.TrimRight();
    CHECK(Same(buf, "one   two"));
    buf.Copy(Text<W>("   a  b   c "));
    buf.TrimAll();
    CHECK(Same(buf, "a b c"));
    buf.Insert(2, Text<W>("xyz "));
    CHECK(Same(buf, "a xyz b c"));
    buf.Delete(0, 2);
    buf.Replace(0, 3, Text<W>("long "));
    CHECK(Same(buf, "long  b c"));
    CHECK(Same(buf.Left(4), "long") && Same(buf.Right(3), "b c") && Same(buf.Mid(6, 1), "b"));
    CHECK(PanicOf([&] { buf.SetLength(71); }) != 0);
    buf.Copy(Text<W>("mIxEd 9z"));
    buf.UpperCase();
    CHECK(Same(buf, "MIXED 9Z"));
    buf.LowerCase();
    CHECK(Same(buf, "mixed 9z"));
    buf.Capitalize();
    CHECK(Same(buf, "Mixed 9z"));
    buf.Fold();
    CHECK(Same(buf, "mixed 9z"));

    buf.Zero();
    buf.AppendJustify(Text<W>("ab"), 5, ERight, '.');
    buf.AppendJustify(Text<W>("cd"), 5, ELeft, '-');
    buf.AppendJustify(Text<W>("ef"), 6, ECenter, '+');
    CHECK(Same(buf, "...abcd---++ef++"));
    buf.Fill('z', 3);
    CHECK(Same(buf, "zzz"));
    buf.Append('!');
    CHECK(Same(buf, "zzz!") && buf.PtrZ()[4] == 0);
}

template <class W>
void TestNumbers() {
    typename W::Buf buf;
    buf.Num(static_cast<TInt64>(-1234567890123456789));
    CHECK(Same(buf, "-1234567890123456789"));
    buf.Num(static_cast<TUint64>(0xFEDCBA9876543210), EHex);
    CHECK(Same(buf, "fedcba9876543210"));
    buf.NumUC(static_cast<TUint64>(0xFEDCBA9876543210), EHex);
    CHECK(Same(buf, "FEDCBA9876543210"));
    buf.Num(static_cast<TUint64>(~0ull), EBinary);  // the longest: it must fit its own buffer
    CHECK(buf.Length() == 64 && buf.Locate(48) == KErrNotFound);
    buf.Num(static_cast<TInt64>(0));
    buf.AppendNum(static_cast<TInt64>(77));
    buf.AppendNumFixedWidth(0xABC, EHex, 6);
    buf.AppendNumFixedWidthUC(0xABCDE, EHex, 3);    // a longer number keeps its first digits
    CHECK(Same(buf, "077000abcABC"));
}

template <class W>
void TestHeapText() {
    constexpr TInt kHeader = 4;                 // HBufC's length, before the text
    constexpr TInt kChar = sizeof(typename W::Char);
    const TInt cells = heap::cells;
    const TInt bytes = heap::bytes;
    typename W::HBuf* text = W::HBuf::New(10);
    CHECK(text != nullptr && text->Length() == 0);
    CHECK(heap::bytes - bytes == kHeader + 10 * kChar);
    text->Des().Copy(Text<W>("0123456789"));
    CHECK(Same(*text, "0123456789"));
    User::Free(text);
    text = W::HBuf::NewMax(7);
    CHECK(text != nullptr && text->Length() == 7 && heap::bytes - bytes == kHeader + 7 * kChar);
    User::Free(text);
    text = Text<W>("copied").Alloc();
    CHECK(text != nullptr && Same(*text, "copied"));
    typename W::HBuf* bigger = text->ReAlloc(30);
    CHECK(bigger != nullptr && Same(*bigger, "copied") && heap::bytes - bytes == kHeader + 30 * kChar);
    User::Free(bigger);
    heap::full = true;
    CHECK(W::HBuf::New(10) == nullptr && W::HBuf::NewMax(10) == nullptr);
    heap::full = false;
    CHECK(heap::cells == cells);
}

// Reads text with one of TLex's Val functions. The error is the result, or the number.
template <class W, class Number, class... Radix>
TInt64 ValueOf(const char* from, Radix... radix) {
    const Text<W> text(from);
    typename W::Lex lex(text);
    Number number = 0;
    const TInt error = lex.Val(number, radix...);
    return error != KErrNone ? error : static_cast<TInt64>(number);
}

template <class W>
void TestLex() {
    const Text<W> text("  first second third");
    typename W::Lex lex(text);
    CHECK(Same(lex.NextToken(), "first") && lex.Offset() == 7);
    CHECK(Same(lex.Remainder(), " second third"));
    lex.SkipSpaceAndMark();
    CHECK(lex.MarkedOffset() == 8);
    typename W::Mark mark;
    lex.Mark(mark);
    lex.SkipCharacters();
    CHECK(lex.TokenLength() == 6 && lex.TokenLength(mark) == 6);
    CHECK(Same(lex.MarkedToken(), "second") && Same(lex.MarkedToken(mark), "second"));
    CHECK(Same(lex.RemainderFromMark(), "second third"));
    CHECK(Same(lex.RemainderFromMark(mark), "second third"));
    CHECK(Same(lex.NextToken(), "third") && lex.Eos());
    CHECK(lex.TokenLength(mark) == 12 && lex.MarkedOffset(mark) == 8);

    // On AArch64 TInt32 is TInt, and TUint32 is TUint: one function serves both.
    CHECK((ValueOf<W, TInt>("-2147483648") == -2147483648ll));
    CHECK((ValueOf<W, TInt32>("2147483648") == KErrOverflow));
    CHECK((ValueOf<W, TUint>("4294967295") == 4294967295ll));
    CHECK((ValueOf<W, TUint32>("12") == 12));   // decimal when no radix is given
    CHECK((ValueOf<W, TUint>("ffffffff", EHex) == 4294967295ll));
    CHECK((ValueOf<W, TUint32>("100000000", EHex) == KErrOverflow));
    CHECK((ValueOf<W, TInt64>("-9223372036854775807") == -9223372036854775807ll));
    CHECK((ValueOf<W, TInt64>("7fffffffffffffff", EHex) == 0x7fffffffffffffff));
    CHECK((ValueOf<W, TInt8>("-128") == -128) && (ValueOf<W, TInt16>("32768") == KErrOverflow));
    CHECK((ValueOf<W, TInt>("x") == KErrGeneral));
}

// Text with characters that take two 16-bit units: a capital and a small Deseret long I.
void TestSurrogates() {
    constexpr TUint kCapital = 0x10400;
    constexpr TUint kSmall = 0x10428;
    const char16_t* const kText = u"a\U00010400b\U00010428B";
    const TPtrC16 text(reinterpret_cast<const TUint16*>(kText), 7);
    CHECK(text.FindCorruptSurrogate() == KErrNotFound);
    CHECK(text.Locate2(kCapital) == 1 && text.Locate2('b') == 3 && text.Locate2(kSmall) == 4);
    CHECK(text.Locate2('x') == KErrNotFound);
    CHECK(text.LocateF2(kSmall) == 1 && text.LocateF2('B') == 3);
    CHECK(text.LocateReverse2(kCapital) == 1 && text.LocateReverse2('B') == 6);
    // Symbian folds the text here, but not the character it looks for.
    CHECK(text.LocateReverseF2(kSmall) == 4 && text.LocateReverseF2('a') == 0);
    CHECK(text.LocateReverseF2(kCapital) == KErrNotFound);
    const TPtrC16 corrupt(reinterpret_cast<const TUint16*>(kText), 5);
    CHECK(corrupt.FindCorruptSurrogate() == 4);

    const struct { const char16_t* pattern; TInt length; TInt place; } kMatches[] = {
        {u"a*", 2, 0}, {u"*B", 2, 6}, {u"*\U00010428*", 4, 4}, {u"*?", 2, 6}, {u"a?b?B", 5, 0},
        {u"*x", 2, KErrNotFound},
    };
    for (const auto& match : kMatches) {
        const TPtrC16 pattern(reinterpret_cast<const TUint16*>(match.pattern), match.length);
        CHECK(text.Match2(pattern) == match.place);
    }

    TBuf16<7> buf(text);
    buf.UpperCase2();
    CHECK(Same(buf, u"A\U00010400B\U00010400B"));
    buf.LowerCase2();
    CHECK(Same(buf, u"a\U00010428b\U00010428b"));
    buf.Copy(text);
    buf.Capitalize2();
    CHECK(Same(buf, u"A\U00010428b\U00010428b"));
    buf.Copy(text);
    buf.Fold2();
    CHECK(Same(buf, u"a\U00010428b\U00010428b"));
    buf.Copy(text);
    buf.Collate2();
    CHECK(Same(buf, u"a\U00010428b\U00010428b"));
    buf.CopyUC2(text);
    CHECK(Same(buf, u"A\U00010400B\U00010400B"));
    buf.CopyLC2(text);
    CHECK(Same(buf, u"a\U00010428b\U00010428b"));
    buf.CopyCP2(text);
    CHECK(Same(buf, u"A\U00010428b\U00010428b"));
    buf.CopyF2(text);
    CHECK(Same(buf, u"a\U00010428b\U00010428b"));
    buf.CopyC2(text);
    CHECK(Same(buf, u"a\U00010428b\U00010428b"));
    // A text that starts with a two-unit character, for the first step of the two capitalisers.
    const TPtrC16 small(reinterpret_cast<const TUint16*>(kText) + 4, 3);
    TBuf16<7> title(small);
    title.Capitalize2();
    CHECK(Same(title, u"\U00010400b"));
    title.CopyCP2(small);
    CHECK(Same(title, u"\U00010400b"));
}

// What the two widths do together, and what depends on where the text lies.
void TestWidths() {
    _LIT(KLiteral, "wide");
    _LIT8(KNarrow, "narrow");
    CHECK(KLiteral().Length() == 4 && Same(KLiteral, "wide"));
    CHECK(Same(KNarrow, "narrow") && Same(_L("made"), "made"));
    CHECK(sizeof(TText) == 2 && sizeof(L"ab") == 6);

    TBuf16<70> wide;
    wide.Copy(KNarrow);
    CHECK(Same(wide, "narrow"));
    TBuf8<70> narrow;
    narrow.Copy(KLiteral);
    CHECK(Same(narrow, "wide"));
    // An accent folds to its base letter in 16-bit text only.
    const TUint16 kAccent[] = {0xC9, 't', 0xE9};
    CHECK(TPtrC16(kAccent, 3).FindF(TPtrC16(kAccent + 2, 1)) == 0);
    CHECK(TPtrC16(kAccent, 3).Find(TPtrC16(kAccent + 2, 1)) == 2);

    alignas(2) TUint8 room[24] = {'a', 'b', 'c', 'd'};
    TPtr8 pointer(room, 4, 20);
    const TPtr16 expanded = pointer.Expand();
    CHECK(Same(expanded, "abcd") && pointer.Length() == 8 && expanded.MaxLength() == 10);
    CHECK(static_cast<const TAny*>(expanded.Ptr()) == room);
    pointer.Collapse();
    CHECK(Same(pointer, "abcd"));

    TPtr8 odd(room + 1, 0, 4);
    CHECK(PanicOf([&] { odd.Expand(); }) == EDes8ExpandOdd);
    CHECK(PanicOf([&] { odd.Collapse(); }) == EDes8CollapseOdd);
#ifdef _DEBUG
    CHECK(PanicOf([&] { TPtrC16 bad(reinterpret_cast<const TUint16*>(room + 1), 0); }) == 1);
#endif
}

class CThing : public CBase {
public:
    TInt64 iNumbers[5];
    TUint8 iMore[1];
};

struct Plain {
    TInt iNumbers[3];
};

bool AllZero(const TAny* from, TInt size) {
    for (TInt i = 0; i < size; ++i) {
        if (static_cast<const TUint8*>(from)[i] != 0) {
            return false;
        }
    }
    return true;
}

// The parts of the headers that every program compiles.
void TestHeaders() {
    const TInt bytes = heap::bytes;
    constexpr TInt kSize = sizeof(CThing);
    CThing* thing = new CThing;
    CHECK(thing != nullptr && heap::bytes - bytes == kSize && AllZero(thing->iNumbers, sizeof(thing->iNumbers)));
    delete thing;
    thing = new (ELeave) CThing;
    CHECK(heap::bytes - bytes == kSize && AllZero(thing->iNumbers, sizeof(thing->iNumbers)));
    delete thing;
    thing = new (100u) CThing;
    CHECK(heap::bytes - bytes == kSize + 100 && AllZero(thing->iMore, 101));
    delete thing;
    thing = new (ELeave, 100u) CThing;
    CHECK(heap::bytes - bytes == kSize + 100 && AllZero(thing->iMore, 101));
    delete thing;
    alignas(16) TUint8 room[kSize + 8];
    for (TUint8& byte : room) {
        byte = 0x55;
    }
    thing = new (static_cast<TAny*>(room)) CThing;
    CHECK(AllZero(thing->iNumbers, sizeof(thing->iNumbers)) && room[kSize] == 0x55);

    heap::full = true;                          // no memory: NULL, and no constructor runs
    CHECK(new CThing == nullptr && new (100u) CThing == nullptr);
    heap::full = false;

    Plain* plain = new (ELeave) Plain;
    CHECK(heap::bytes - bytes == 12);
    User::Free(plain);
    plain = new (ELeave, 8u) Plain;
    CHECK(heap::bytes - bytes == 20);
    User::Free(plain);
    plain = new (ELeave) Plain[4];
    CHECK(heap::bytes - bytes == 48);
    User::Free(plain);
    CHECK(heap::bytes == bytes);

    // Addresses that change when they are cut to 32 bits. Those of the kernel do not: half of one,
    // widened with its sign, is the whole address again. Nothing reads the texts.
    const TDesC8* const one = reinterpret_cast<const TDesC8*>(0x123456789ABCull);
    const TDesC8* const two = reinterpret_cast<const TDesC8*>(0x223456789AB8ull);
    const SCapabilitySet none = {};
    TPlatSecDiagnostic both(TPlatSecDiagnostic::ELoaderCapabilityViolation2, *one, *two, none);
    CHECK(both.String1() == one && both.String2() == two);
    TPlatSecDiagnostic second(TPlatSecDiagnostic::ELoaderCapabilityViolation1, -5, *two, none);
    CHECK(second.iArg1 == -5 && second.String2() == two);
}

const LCharSet kCharacters = {nullptr, nullptr};    // the standard Unicode tables, for no country

}  // namespace

void TestText() {
    TestSearch<Narrow>();
    TestSearch<Wide>();
    TestEditing<Narrow>();
    TestEditing<Wide>();
    TestNumbers<Narrow>();
    TestNumbers<Wide>();
    TestHeapText<Narrow>();
    TestHeapText<Wide>();
    TestLex<Narrow>();
    TestLex<Wide>();
    TestSurrogates();
    TestWidths();
    TestHeaders();
}

// --- Stand-ins for the rest of the user library --------------------------------------
void Panic(TCdtPanic reason) {
    Caught("user panic", reason);
}

void User::Panic(const TDesC&, TInt reason) {
    Caught("panic", reason);
}

void User::Invariant() {
    heap::Stop("not a proper descriptor", 0);
}

TAny* User::Alloc(TInt size) {
    return heap::Alloc(size);
}

TAny* User::AllocL(TInt size) {
    TAny* cell = heap::Alloc(size);
    if (cell == nullptr) {
        heap::Stop("leave", KErrNoMemory);
    }
    return cell;
}

TAny* User::AllocZ(TInt size) {
    TAny* cell = heap::Alloc(size);
    if (cell != nullptr) {
        Mem::FillZ(cell, size);
    }
    return cell;
}

TAny* User::AllocZL(TInt size) {
    TAny* cell = AllocL(size);
    Mem::FillZ(cell, size);
    return cell;
}

TAny* User::ReAlloc(TAny* cell, TInt size, TInt) {
    return heap::ReAlloc(cell, size);
}

TInt User::AllocLen(const TAny* cell) {
    return heap::Length(cell);
}

void User::Free(TAny* cell) {
    heap::Free(cell);
}

CBase::~CBase() {}

TInt CBase::Extension_(TUint, TAny*&, TAny*) {
    return KErrExtensionNotSupported;
}

TInt User::StringLength(const TUint8* text) {
    TInt length = 0;
    while (text[length] != 0) {
        ++length;
    }
    return length;
}

TInt User::StringLength(const TUint16* text) {
    TInt length = 0;
    while (text[length] != 0) {
        ++length;
    }
    return length;
}

// As euser/us_exec.cpp has them. The one there also asks the kernel for the character tables.
const LCharSet* GetLocaleCharSet() {
    return &kCharacters;
}

TUint User::Fold(TUint c) {
    return TUnicode(c).Fold(TChar::EFoldStandard, nullptr);
}

TUint User::Collate(TUint c) {
    return TUnicode(c).Fold(TChar::EFoldStandard, nullptr);
}

TUint User::LowerCase(TUint c) {
    return TUnicode(c).GetLowerCase(nullptr);
}

TUint User::UpperCase(TUint c) {
    return TUnicode(c).GetUpperCase(nullptr);
}

TUint User::TitleCase(TUint c) {
    return TUnicode(c).GetTitleCase(nullptr);
}

TChar::TCategory TChar::GetCategory() const {
    return TUnicode(iChar).GetCategory(nullptr);
}

TInt TChar::GetCombiningClass() const {
    return TUnicode(iChar).GetCombiningClass(nullptr);
}

TBool TChar::IsAlpha() const {
    return GetCategory() <= TChar::EMaxLetterOrLetterModifierCategory;
}

TBool TChar::IsSpace() const {
    return (iChar <= 0x0D && iChar >= 0x09) || (GetCategory() & 0xF0) == TChar::ESeparatorGroup;
}

TBool TChar::IsHexDigit() const {
    return iChar <= 'f' && iChar >= '0' && (iChar <= '9' || iChar >= 'a' || (iChar >= 'A' && iChar <= 'F'));
}
