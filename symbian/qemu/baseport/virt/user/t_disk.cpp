// Checks QEMU's virtual disk across restarts: run.py disk. The PC puts files on it, and reads the
// ones from here after the last start.

#include <e32base.h>
#include <e32debug.h>
#include <f32file.h>

namespace {

constexpr TInt kSize = 200000;                  // more than one request of the driver

int checks = 0;
int failed = 0;

void Check(bool right, const char* what, TInt value = 0) {
    ++checks;
    if (!right) {
        ++failed;
        RDebug::Printf("FAIL: %s (%d)", what, value);
    }
}

// The content of the big files. run.py makes the same.
TUint8 Expected(TInt i, TInt start) {
    return static_cast<TUint8>(i * 7 + (i >> 8) + start);
}

// Reads it in parts that do not fit the disk's sectors.
void CheckBig(RFs& fs, const TDesC& name, TInt start) {
    RFile file;
    TInt r = file.Open(fs, name, EFileRead);
    Check(r == KErrNone, "a big file opens", r);
    if (r != KErrNone) {
        return;
    }
    TInt size = 0;
    Check(file.Size(size) == KErrNone && size == kSize, "its size", size);
    TBuf8<1777> part;
    TInt at = 0;
    TInt wrong = 0;
    while ((r = file.Read(part)) == KErrNone && part.Length()) {
        for (TInt i = 0; i < part.Length(); ++i, ++at) {
            wrong += part[i] != Expected(at, start);
        }
    }
    file.Close();
    Check(r == KErrNone && at == kSize, "it is read to its end", r);
    Check(wrong == 0, "its content", wrong);
}

void WriteBig(RFs& fs, const TDesC& name, TInt start) {
    HBufC8* const text = HBufC8::New(kSize);
    Check(text != nullptr, "memory");
    if (!text) {
        return;
    }
    TPtr8 all(text->Des());
    for (TInt i = 0; i < kSize; ++i) {
        all.Append(Expected(i, start));
    }
    RFile file;
    TInt r = file.Create(fs, name, EFileWrite);
    Check(r == KErrNone, "a big file is made", r);
    if (r == KErrNone) {
        r = file.Write(all.Left(777));
        Check(r == KErrNone, "a small part is written", r);
        r = file.Write(all.Mid(777));
        Check(r == KErrNone, "the rest is written", r);
        file.Close();
    }
    delete text;
}

}  // namespace

TInt E32Main() {
    RFs fs;
    TInt r = fs.Connect();
    Check(r == KErrNone, "the file server", r);
    TDriveInfo drive;
    r = fs.Drive(drive, EDriveC);
    Check(r == KErrNone && drive.iType == EMediaHardDisk, "C: is the virtual disk", drive.iType);
    CheckBig(fs, _L("C:\\From the PC\\A big file.bin"), 0);
    TEntry entry;
    r = fs.Entry(_L("C:\\From the PC\\\x0646\x0648\x0646.txt"), entry);  // "Noon" in Arabic
    Check(r == KErrNone && entry.iSize == 6, "a file with an Arabic name", r);

    // How often was it started with this disk?
    RFile file;
    TBuf8<1> count;
    r = file.Open(fs, _L("C:\\starts.txt"), EFileWrite);
    if (r == KErrNotFound) {
        r = file.Create(fs, _L("C:\\starts.txt"), EFileWrite);
        count = _L8("0");
    } else if (r == KErrNone) {
        r = file.Read(0, count);
    }
    Check(r == KErrNone && count.Length() == 1, "the count of starts", r);
    if (count.Length() == 1) {
        const TInt start = ++count[0] - '0';
        r = file.Write(0, count);
        Check(r == KErrNone, "the new count", r);
        file.Close();
        TFileName name;
        for (TInt i = 1; i <= start; ++i) {
            name.Format(_L("C:\\From Symbian\\Start number %d.bin"), i);
            if (i == start) {
                r = fs.MkDirAll(name);
                Check(r == KErrNone || r == KErrAlreadyExists, "a folder", r);
                WriteBig(fs, name, i);
            }
            CheckBig(fs, name, i);
        }
        RDebug::Printf("Start %d", start);
    }
    fs.Close();
    RDebug::Printf("%d checks, %d failed", checks, failed);
    return failed ? KErrGeneral : KErrNone;
}
