// Tries the services that the home screen needs, as the home screen uses them: run.py home. Symbian's
// service framework finds the content server by its name, and the server keeps the items in a database.

#include <hspsodt.h>
#include <hspsrequestclient.h>
#include <liwgenericparam.h>
#include <liwservicehandler.h>
#include <liwvariant.h>

#include "start.h"

namespace {

_LIT8(KService, "Service.ContentPublishing");
_LIT8(KInterface, "IDataSource");

void Check(const char* what, TInt result) {
    RDebug::Printf("Home: %s: %d", what, result);
    if (result != KErrNone) User::Leave(KErrGeneral);  // the services have errors of their own above 1000
}

/** What a command gives back: an error, or the number of items that it found. */
TInt ResultL(MLiwInterface& source, const TDesC8& command, CLiwDefaultMap& item, TInt* found = nullptr) {
    CLiwGenericParamList* const in = CLiwGenericParamList::NewLC();
    CLiwGenericParamList* const out = CLiwGenericParamList::NewLC();
    in->AppendL(TLiwGenericParam(_L8("type"), TLiwVariant(_L("cp_data"))));
    in->AppendL(TLiwGenericParam(found ? _L8("filter") : _L8("item"), TLiwVariant(&item)));
    source.ExecuteCmdL(command, *in, *out);
    TInt at = 0;
    const TLiwGenericParam* const error = out->FindFirst(at, _L8("ErrorCode"));
    TInt result = error ? error->Value().AsTInt32() : KErrNotFound;
    if (found && result == KErrNone) {
        *found = 0;
        at = 0;
        if (const TLiwGenericParam* const results = out->FindFirst(at, _L8("results"))) {
            CLiwIterable* const list = results->Value().AsIterable();
            TLiwVariant value;
            value.PushL();
            while (list->NextL(value)) {
                CLiwDefaultMap* const map = CLiwDefaultMap::NewLC();
                value.Get(*map);
                TLiwVariant data, text;
                data.PushL();
                text.PushL();
                if (map->FindL(_L8("data_map"), data) && data.AsMap()->FindL(_L8("title"), text) && text.AsDes() == _L("Good evening"))
                    ++*found;
                CleanupStack::PopAndDestroy(3);
            }
            CleanupStack::PopAndDestroy();
        }
    }
    CleanupStack::PopAndDestroy(2);
    return result;
}

void TryContentServerL() {
    CLiwServiceHandler* const services = CLiwServiceHandler::NewLC();
    CLiwCriteriaItem* const service = CLiwCriteriaItem::NewLC(1, KInterface, KService);
    service->SetServiceClass(TUid::Uid(KLiwClassBase));
    RCriteriaArray wanted;
    CleanupClosePushL(wanted);
    wanted.AppendL(service);
    Check("the framework has the service", services->AttachL(wanted));
    CLiwGenericParamList& in = services->InParamListL();  // each call empties the list
    CLiwGenericParamList& out = services->OutParamListL();
    services->ExecuteServiceCmdL(*service, in, out);
    TInt at = 0;
    const TLiwGenericParam* const found = out.FindFirst(at, KInterface);
    Check("it gives its interface", found ? KErrNone : KErrNotFound);
    MLiwInterface* const source = found->Value().AsInterface();
    CleanupClosePushL(*source);

    CLiwDefaultMap* const item = CLiwDefaultMap::NewLC();
    item->InsertL(_L8("publisher"), TLiwVariant(_L("noon")));
    item->InsertL(_L8("content_type"), TLiwVariant(_L("greeting")));
    item->InsertL(_L8("content_id"), TLiwVariant(_L("first")));
    CLiwDefaultMap* const filter = CLiwDefaultMap::NewLC();
    filter->InsertL(_L8("publisher"), TLiwVariant(_L("noon")));
    CLiwDefaultMap* const data = CLiwDefaultMap::NewLC();
    data->InsertL(_L8("title"), TLiwVariant(_L("Good evening")));
    item->InsertL(_L8("data_map"), TLiwVariant(data));
    Check("an item is added", ResultL(*source, _L8("Add"), *item));
    TInt count = -1;
    Check("the items are listed", ResultL(*source, _L8("GetList"), *filter, &count));
    Check("the item has its text", count == 1 ? KErrNone : KErrCorrupt);
    CleanupStack::PopAndDestroy(7);
}

class ThemeObserver : public MhspsClientRequestServiceObserver {
    void HandlehspsRequestClientMessageL(ThspsServiceCompletedMessage, ChspsRequestNotificationParams&) override {}
};

/** The server starts with the first client. It has no home screen to give yet, and must say so. */
void TryThemeServerL() {
    ThemeObserver observer;
    ChspsRequestClient* client = nullptr;
    TRAPD(r, client = ChspsRequestClient::NewL(observer));
    Check("the theme server starts", r);
    CleanupStack::PushL(client);
    ChspsODT* const theme = ChspsODT::NewL();
    CleanupStack::PushL(theme);
    const TInt activeIdle = 0x10275102;  // the app that the themes of the home screen are for
    Check("it has no home screen", client->hspsGetODT(activeIdle, *theme) == EhspsGetODTFailed ? KErrNone : KErrGeneral);
    CleanupStack::PopAndDestroy(2);
}

void MainL() {
    StartServerL(_L("sysagt2svr.exe"));  // says, among other things, that no backup runs
    StartServerL(_L("ssmutilsrv.exe"));
    SetStateNormalL();
    TryContentServerL();
    TryThemeServerL();
    RDebug::Printf("Home: done");
}

}  // namespace

TInt E32Main() {
    CTrapCleanup* const cleanup = CTrapCleanup::New();
    CActiveScheduler* const scheduler = new CActiveScheduler;  // the service framework needs one
    CActiveScheduler::Install(scheduler);
    TRAPD(r, MainL());
    if (r != KErrNone) RDebug::Printf("t_home: %d", r);
    User::WaitForAnyRequest();  // or the window server starts this again
    delete scheduler;
    delete cleanup;
    return r;
}
