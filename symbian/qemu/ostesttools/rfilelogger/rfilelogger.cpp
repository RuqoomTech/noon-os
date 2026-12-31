// RFileFlogger without a server: see test/rfilelogger.h.

#include <test/rfilelogger.h>

EXPORT_C RFileFlogger::RFileFlogger() {}

EXPORT_C RFileFlogger::~RFileFlogger() {}

EXPORT_C TInt RFileFlogger::Connect() {
    return KErrNotSupported;
}

EXPORT_C TInt RFileFlogger::CreateLog(const TDesC&, TLogMode) {
    return KErrNotSupported;
}

EXPORT_C void RFileFlogger::Log(const TText8*, TInt, TLogSeverity, TRefByValue<const TDesC>, ...) {}

EXPORT_C void RFileFlogger::Log(const TText8*, TInt, TLogSeverity, TInt, TExtraLogField*, TRefByValue<const TDesC>, ...) {}

EXPORT_C void RFileFlogger::Log(const TText8*, TInt, TLogSeverity, TRefByValue<const TDesC>, VA_LIST) {}

EXPORT_C void RFileFlogger::Log(const TText8*, TInt, TLogSeverity, TInt, TExtraLogField*, TRefByValue<const TDesC>,
                                VA_LIST) {}

EXPORT_C void RFileFlogger::SetLogLevel(TLogSeverity) {}

EXPORT_C void RFileFlogger::Close() {}
