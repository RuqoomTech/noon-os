// Checks the file server and the loader with files of the ROM: run.py e32test t_files.

#include <e32base.h>
#include <e32debug.h>
#include <f32file.h>

namespace {

int checks = 0;
int failed = 0;

void Check(bool right, const char* what, TInt value = 0) {
    ++checks;
    if (!right) {
        ++failed;
        RDebug::Printf("FAIL: %s (%d)", what, value);
    }
}

// The folder with the programs: every entry, and one of them on its own.
void CheckFolder(RFs& fs) {
    RDir folder;
    TInt r = folder.Open(fs, _L("Z:\\sys\\bin\\*"), KEntryAttNormal);
    Check(r == KErrNone, "the folder opens", r);
    TInt files = 0;
    bool found = false;
    TEntry entry;
    while ((r = folder.Read(entry)) == KErrNone) {
        ++files;
        TBuf8<KMaxFileName> name;
        name.Copy(entry.iName);
        RDebug::Printf("  %S, %d bytes", &name, entry.iSize);
        found = found || entry.iName.CompareF(_L("euser.dll")) == 0;
    }
    folder.Close();
    Check(r == KErrEof, "the folder is read to its end", r);
    Check(files > 5 && found, "it has the files of the ROM", files);

    r = fs.Entry(_L("Z:\\sys\\bin\\euser.dll"), entry);
    Check(r == KErrNone && entry.iSize > 100000, "one entry", r);
    r = fs.Entry(_L("Z:\\sys\\bin\\none.dll"), entry);
    Check(r == KErrNotFound, "a file that is not there", r);
    r = fs.Entry(_L("Z:\\none\\none.dll"), entry);
    Check(r == KErrPathNotFound, "a folder that is not there", r);
}

// A file, read in parts and compared with the ROM itself.
void CheckFile(RFs& fs) {
    RFile file;
    TInt r = file.Open(fs, _L("Z:\\sys\\bin\\euser.dll"), EFileRead);
    Check(r == KErrNone, "the file opens", r);
    TInt size = 0;
    r = file.Size(size);
    Check(r == KErrNone && size > 100000, "its size", r);
    const TUint8* const inRom = fs.IsFileInRom(_L("Z:\\sys\\bin\\euser.dll"));
    Check(inRom != nullptr, "its address");
    TBuf8<1000> part;
    TInt at = 0;
    bool same = inRom != nullptr;
    while (same && at < size) {
        r = file.Read(part);
        same = r == KErrNone && part.Length() > 0 && part == TPtrC8(inRom + at, part.Length());
        at += part.Length();
    }
    Check(same && at == size, "what it holds", at);
    r = file.Read(size - 3, part);
    Check(r == KErrNone && part.Length() == 3, "its end", part.Length());
    file.Close();
    r = file.Open(fs, _L("Z:\\sys\\bin\\euser.dll"), EFileWrite);
    Check(r == KErrAccessDenied, "nobody writes to the ROM", r);
}

void CheckDrives(RFs& fs) {
    TDriveList list;
    TInt r = fs.DriveList(list);
    Check(r == KErrNone && list[EDriveZ] != 0, "the drives", r);
    TVolumeInfo volume;
    r = fs.Volume(volume, EDriveZ);
    Check(r == KErrNone && volume.iDrive.iType == EMediaRom, "drive Z", r);
    Check(volume.iSize > 0, "its size");
}

}  // namespace

TInt E32Main() {
    RFs fs;
    const TInt r = fs.Connect();
    Check(r == KErrNone, "the file server answers", r);
    if (r == KErrNone) {
        CheckFolder(fs);
        CheckFile(fs);
        CheckDrives(fs);
    }
    fs.Close();
    RDebug::Printf("%d checks, %d failed", checks, failed);
    return failed ? KErrGeneral : KErrNone;
}
