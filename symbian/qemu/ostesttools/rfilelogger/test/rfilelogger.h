// The interface of RFileLogger, Symbian's writer of test logs in XML. Its source was never released;
// TEF, the test framework, needs the class and the types here even when it writes no XML.

#ifndef __ET_RFILELOGGER_H__
#define __ET_RFILELOGGER_H__

#include <e32base.h>

const TInt KMaxSizOfTag = 128;
const TInt KMaxSizOfString = 256;
const TInt KMaxFilename = 50;

struct TExtraLogField {
    TBuf<KMaxSizOfTag> iLogFieldName;
    TBuf<KMaxSizOfString> iLogFieldValue;
};

/** Symbian's class, without a server: Connect answers KErrNotSupported and nothing is written. */
class RFileFlogger {
public:
    enum TLogMode { ELogModeAppend, ELogModeOverWrite };
    enum TLogSeverity { ESevrErr = 1, ESevrHigh, ESevrWarn, ESevrMedium, ESevrInfo, ESevrLow, ESevrTEFUnit, ESevrAll };

    IMPORT_C RFileFlogger();
    IMPORT_C ~RFileFlogger();
    IMPORT_C TInt Connect();
    IMPORT_C TInt CreateLog(const TDesC& aLogFilePath, TLogMode aMode);
    IMPORT_C void Log(const TText8* aFile, TInt aLine, TLogSeverity aSeverity, TRefByValue<const TDesC> aFmt, ...);
    IMPORT_C void Log(const TText8* aFile, TInt aLine, TLogSeverity aSeverity, TInt aCount, TExtraLogField* aFields,
                      TRefByValue<const TDesC> aFmt, ...);
    IMPORT_C void Log(const TText8* aFile, TInt aLine, TLogSeverity aSeverity, TRefByValue<const TDesC> aFmt,
                      VA_LIST aList);
    IMPORT_C void Log(const TText8* aFile, TInt aLine, TLogSeverity aSeverity, TInt aCount, TExtraLogField* aFields,
                      TRefByValue<const TDesC> aFmt, VA_LIST aList);
    IMPORT_C void SetLogLevel(TLogSeverity aLogLevel);
    IMPORT_C void Close();
};

#endif
