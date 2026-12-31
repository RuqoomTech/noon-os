# Headers that are not part of a package here

`public/` holds headers whose component was never released. They come unchanged from the public
headers of the Symbian^3 kit.

| Files | From |
| --- | --- |
| `sacls.h`, `saclscommon.h`, `saclsdefines.h`, `bldregional.hrh` | SymbianSource `oss.API_REF.Public_API`, commit `c8cfcfafc002d82a4e96f1197865cc7acf7f6fc3`, folder `epoc32/include` |

`variant/`, `generated/` and `bld.inf` are ours. `bld.inf` also exports single headers of packages whose
own `bld.inf` was not imported.
