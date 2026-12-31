// Our own check of the character set library (task 5.6): Symbian's tests of it need TestExecute.

#include <charconv.h>
#include <e32test.h>
#include <f32file.h>
#include <utf.h>

namespace {

RTest test(_L("T_LETTERS"));

void Utf8L() {
    // "Noon", noon in Arabic, a Chinese character, and one beyond 16 bits (U+1F600)
    _LIT(KText, "Noon \x0646\x0648\x0646 \x65E5 \xD83D\xDE00");
    _LIT8(KUtf8, "Noon \xD9\x86\xD9\x88\xD9\x86 \xE6\x97\xA5 \xF0\x9F\x98\x80");
    HBufC8* utf8 = CnvUtfConverter::ConvertFromUnicodeToUtf8L(KText);
    test(*utf8 == KUtf8);
    HBufC16* text = CnvUtfConverter::ConvertToUnicodeFromUtf8L(*utf8);
    test(*text == KText);
    delete text;
    delete utf8;

    TBuf8<4> small;                             // room for two Arabic letters: the third is left over
    test(CnvUtfConverter::ConvertFromUnicodeToUtf8(small, _L("\x0646\x0648\x0646")) == 1);
    test(small == _L8("\xD9\x86\xD9\x88"));
    TBuf<8> bad;                                // the first half of a letter alone
    test(CnvUtfConverter::ConvertToUnicodeFromUtf8(bad, _L8("a\xD9")) == 1);
    test(bad == _L("a"));
}

void Latin1L(RFs& fs) {
    CCnvCharacterSetConverter* converter = CCnvCharacterSetConverter::NewLC();
    test(converter->PrepareToConvertToOrFromL(KCharacterSetIdentifierIso88591, fs) == CCnvCharacterSetConverter::EAvailable);
    TBuf8<16> foreign;
    TInt lost = 0;
    test(converter->ConvertFromUnicode(foreign, _L("caf\x00E9 \x0646"), lost) == 0);
    test(lost == 1);                            // there is no noon in Latin 1
    test(foreign == _L8("caf\xE9 \x1A"));
    TBuf<16> text;
    TInt state = CCnvCharacterSetConverter::KStateDefault;
    test(converter->ConvertToUnicode(text, _L8("caf\xE9"), state) == 0);
    test(text == _L("caf\x00E9"));
    test(converter->ConvertStandardNameOfCharacterSetToIdentifierL(_L8("UTF-8"), fs) == KCharacterSetIdentifierUtf8);
    CleanupStack::PopAndDestroy(converter);
}

void RunL() {
    test.Next(_L("UTF-8"));
    Utf8L();
    test.Next(_L("Latin 1"));
    RFs fs;
    User::LeaveIfError(fs.Connect());
    Latin1L(fs);
    fs.Close();
}

}  // namespace

TInt E32Main() {
    test.Title();
    test.Start(_L("Letters of other systems"));
    CTrapCleanup* cleanup = CTrapCleanup::New();
    TRAPD(r, RunL());
    test(r == KErrNone);
    delete cleanup;
    test.End();
    test.Close();
    return KErrNone;
}
