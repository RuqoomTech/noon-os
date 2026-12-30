// Runs Symbian's own test programs, one after the other (task 3.41): every t_*.exe of the ROM.
// The ROM e32test.oby has them. The loader does this from Phase 4 on.

#include "kerneltest.h"

#include <e32rom.h>

#include "fwcfg.h"

namespace {

// An entry ends at a multiple of 8 (ADR 0033).
TInt EntrySize(const TRomEntry& entry) { return (_FOFF(TRomEntry, iName) + 2 * entry.iNameLength + 7) & ~7; }

const TRomDir& Folder(const TRomDir& parent, const char* name) {
    const auto* at = reinterpret_cast<const TUint8*>(&parent.iEntry);
    const auto* const end = at + parent.iSize;
    while (at < end) {
        const auto& entry = *reinterpret_cast<const TRomEntry*>(at);
        const auto* letters = reinterpret_cast<const TUint16*>(entry.iName);
        if (letters[0] == name[0] && letters[1] == name[1] && letters[2] == name[2]) {
            return *reinterpret_cast<const TRomDir*>(entry.iAddressLin);
        }
        at += EntrySize(entry);
    }
    return parent;
}

// Runs one program to its end, and says how that was.
void Run(const TRomEntry& entry, const TDesC8& name) {
    TProcessCreateInfo info;
    Epoc::RomProcessInfo(info, *reinterpret_cast<const TRomImageHeader*>(entry.iAddressLin));
    info.iFileName = _L8("z:\\sys\\bin\\");
    info.iRootNameOffset = info.iFileName.Length();
    info.iRootNameLength = name.Length() - 4;
    info.iFileName.Append(name);
    info.iExtOffset = info.iFileName.Length() - 4;

    NKern::ThreadEnterCS();
    DProcess* process = nullptr;
    HBuf* none = nullptr;
    TInt r = Kern::ProcessCreate(process, info, none, nullptr);
    if (r == KErrNone) {
        r = process->Loaded(info);
    }
    if (r != KErrNone) {
        NKern::ThreadLeaveCS();
        Check(false, "the program starts", r);
        return;
    }
    process->Open();
    const TUint32 before = NKern::TickCount();
    NKern::LockSystem();
    process->Resume();
    NKern::UnlockSystem();
    while (process->iExitType == EExitPending) {
        NKern::Sleep(5);
    }
    const TInt ms = static_cast<TInt>(NKern::TickCount() - before);
    const bool right = process->iExitType == EExitKill && process->iExitReason == KErrNone;
    Kern::Printf("%s %S: %d ms", right ? "PASS" : "FAIL", &name, ms);
    if (!right) {
        Kern::Printf("exit type %d, reason %d, category %S", process->iExitType, process->iExitReason, &process->iExitCategory);
    }
    Check(right, "the program ends well", __LINE__);
    process->Close(nullptr);
    NKern::ThreadLeaveCS();
}

}  // namespace

bool RunPrograms() {
    TBuf8<32> only;                             // run.py --test NAME
    const TInt length = virt::FwCfgRead("opt/noon/test", const_cast<TUint8*>(only.Ptr()), only.MaxLength());
    only.SetLength(length > 0 ? length : 0);

    const auto& roots = *reinterpret_cast<const TRomRootDirectoryList*>(Epoc::RomHeader().iRomRootDirectoryList);
    const auto& root = *reinterpret_cast<const TRomDir*>(roots.iRootDir[0].iAddressLin);
    const TRomDir& folder = Folder(Folder(root, "sys"), "bin");
    const auto* at = reinterpret_cast<const TUint8*>(&folder.iEntry);
    const auto* const end = at + folder.iSize;
    bool any = false;
    while (at < end) {
        const auto& entry = *reinterpret_cast<const TRomEntry*>(at);
        TBuf8<64> name;
        for (TInt i = 0; i < entry.iNameLength; ++i) {
            name.Append(TChar(reinterpret_cast<const TUint16*>(entry.iName)[i]));
        }
        if (name.Length() > 6 && name[0] == 't' && name[1] == '_') {
            any = true;
            if (only.Length() == 0 || (only.Length() + 4 == name.Length() && name.Left(only.Length()) == only)) {
                Kern::Printf("Program %S", &name);
                Run(entry, name);
            }
        }
        at += EntrySize(entry);
    }
    return any;
}
