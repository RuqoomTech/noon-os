// What the tests of user code share (text.cpp and format.cpp).
#pragma once

#include "check.h"

// text.cpp stands in for the user library, so it is the one that sees each panic.
void CatchPanics();
TInt CaughtPanic();                             // the first one, or 0

// Runs code that must panic, and says with what. The stand-in for Panic returns, so the code
// must do no harm afterwards.
template <class Code>
TInt PanicOf(Code code) {
    CatchPanics();
    code();
    return CaughtPanic();
}

// The names of each width, so that one test does both.
struct Narrow {
    using Char = TUint8;
    using Des = TDesC8;
    using PtrC = TPtrC8;
    using Ptr = TPtr8;
    using Buf = TBuf8<70>;
    using Long = TBuf8<300>;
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
    using Long = TBuf16<300>;
    using HBuf = HBufC16;
    using Lex = TLex16;
    using Mark = TLexMark16;
};

// Plain C++ comparison: Symbian's own is among the things under test.
inline bool Same(const TDesC8& a, const char* b) {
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
template <class W, TInt kRoom = 60>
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
    typename W::Char text[kRoom];
};
