#include "TSMTelemetryClient.h"

#include "HttpModule.h"
#include "Internationalization/Regex.h"
#include "Interfaces/IHttpRequest.h"
#include "Interfaces/IHttpResponse.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"

namespace
{
    bool IsTimezoneAwareIso8601(const FString& Value, FDateTime& OutDateTime)
    {
        static const FRegexPattern Pattern(
            TEXT("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})$")
        );
        FRegexMatcher Matcher(Pattern, Value);
        return Matcher.FindNext() && FDateTime::ParseIso8601(*Value, OutDateTime);
    }
}

bool FTSMTelemetryClient::Configure(const FString& InBaseUrl, const FString& InBearerToken)
{
    FString Candidate = InBaseUrl;
    Candidate.TrimStartAndEndInline();
    Candidate.RemoveFromEnd(TEXT("/"));

    const bool bHttps = Candidate.StartsWith(TEXT("https://"), ESearchCase::IgnoreCase);
    const bool bLocalHttp =
        Candidate.Equals(TEXT("http://localhost"), ESearchCase::IgnoreCase) ||
        Candidate.StartsWith(TEXT("http://localhost:"), ESearchCase::IgnoreCase) ||
        Candidate.Equals(TEXT("http://127.0.0.1"), ESearchCase::IgnoreCase) ||
        Candidate.StartsWith(TEXT("http://127.0.0.1:"), ESearchCase::IgnoreCase) ||
        Candidate.Equals(TEXT("http://[::1]"), ESearchCase::IgnoreCase) ||
        Candidate.StartsWith(TEXT("http://[::1]:"), ESearchCase::IgnoreCase);

    FString HttpsAuthority;
    if (bHttps)
    {
        const FString AuthorityAndPath = Candidate.RightChop(8);
        if (!AuthorityAndPath.Split(TEXT("/"), &HttpsAuthority, nullptr))
        {
            HttpsAuthority = AuthorityAndPath;
        }
    }

    const int32 SchemeSeparator = Candidate.Find(TEXT("://"));
    const FString AuthorityAndRemainder = SchemeSeparator == INDEX_NONE
        ? FString()
        : Candidate.Mid(SchemeSeparator + 3);
    const bool bHasPath = AuthorityAndRemainder.Contains(TEXT("/"));

    if ((!bHttps && !bLocalHttp) ||
        (bHttps && HttpsAuthority.IsEmpty()) ||
        bHasPath ||
        Candidate.Contains(TEXT("@")) ||
        Candidate.Contains(TEXT("?")) ||
        Candidate.Contains(TEXT("#")) ||
        Candidate.Contains(TEXT("\n")) ||
        Candidate.Contains(TEXT("\r")) ||
        Candidate.Contains(TEXT("\t")) ||
        Candidate.Contains(TEXT(" ")))
    {
        BaseUrl.Reset();
        BearerToken.Reset();
        return false;
    }

    if (InBearerToken.Len() > 4096 ||
        InBearerToken.Contains(TEXT("\n")) ||
        InBearerToken.Contains(TEXT("\r")) ||
        InBearerToken.Contains(TEXT("\t")) ||
        InBearerToken.Contains(TEXT(" ")))
    {
        BaseUrl.Reset();
        BearerToken.Reset();
        return false;
    }

    BaseUrl = Candidate;
    BearerToken = InBearerToken;
    return true;
}

bool FTSMTelemetryClient::IsConfigured() const
{
    return !BaseUrl.IsEmpty();
}

bool FTSMTelemetryClient::ValidateOptions(const FTSMTelemetrySearchOptions& Options) const
{
    if (Options.Query.TrimStartAndEnd().IsEmpty() || Options.Query.Len() > 2048)
    {
        return false;
    }

    if (!Options.GaugeId.IsEmpty())
    {
        if (Options.GaugeId.Len() != 8)
        {
            return false;
        }
        for (const TCHAR Character : Options.GaugeId)
        {
            if (!FChar::IsDigit(Character))
            {
                return false;
            }
        }
    }

    if (!Options.BoundingBox.IsEmpty())
    {
        if (Options.BoundingBox.Num() != 4)
        {
            return false;
        }
        for (const double Coordinate : Options.BoundingBox)
        {
            if (!FMath::IsFinite(Coordinate))
            {
                return false;
            }
        }
        const double West = Options.BoundingBox[0];
        const double South = Options.BoundingBox[1];
        const double East = Options.BoundingBox[2];
        const double North = Options.BoundingBox[3];
        if (West < -180.0 || East > 180.0 || West >= East ||
            South < -90.0 || North > 90.0 || South >= North)
        {
            return false;
        }
    }

    FDateTime SinceTime;
    FDateTime UntilTime;
    if ((!Options.Since.IsEmpty() && !IsTimezoneAwareIso8601(Options.Since, SinceTime)) ||
        (!Options.Until.IsEmpty() && !IsTimezoneAwareIso8601(Options.Until, UntilTime)) ||
        (!Options.Since.IsEmpty() && !Options.Until.IsEmpty() && SinceTime > UntilTime))
    {
        return false;
    }

    if (!Options.SpatialLayer.IsEmpty() &&
        Options.SpatialLayer != TEXT("idnr_floodways") &&
        Options.SpatialLayer != TEXT("parcels"))
    {
        return false;
    }

    return Options.K >= 1 && Options.K <= 100 &&
        Options.MaxCandidates >= 1 && Options.MaxCandidates <= 50000;
}

void FTSMTelemetryClient::Search(
    const FTSMTelemetrySearchOptions& Options,
    TFunction<void(bool, const FString&)> Completion
) const
{
    if (!Completion)
    {
        return;
    }
    if (!IsConfigured())
    {
        Completion(false, TEXT("TSM telemetry client is not configured"));
        return;
    }
    if (!ValidateOptions(Options))
    {
        Completion(false, TEXT("TSM telemetry search options failed validation"));
        return;
    }

    TSharedRef<FJsonObject> Body = MakeShared<FJsonObject>();
    Body->SetStringField(TEXT("query"), Options.Query.TrimStartAndEnd());
    Body->SetNumberField(TEXT("k"), Options.K);
    Body->SetNumberField(TEXT("max_candidates"), Options.MaxCandidates);

    if (!Options.GaugeId.IsEmpty())
    {
        Body->SetStringField(TEXT("gauge_id"), Options.GaugeId);
    }
    if (!Options.Since.IsEmpty())
    {
        Body->SetStringField(TEXT("since"), Options.Since);
    }
    if (!Options.Until.IsEmpty())
    {
        Body->SetStringField(TEXT("until"), Options.Until);
    }
    if (!Options.SpatialLayer.IsEmpty())
    {
        Body->SetStringField(TEXT("spatial_layer"), Options.SpatialLayer);
    }
    if (!Options.BoundingBox.IsEmpty())
    {
        TArray<TSharedPtr<FJsonValue>> Coordinates;
        for (const double Coordinate : Options.BoundingBox)
        {
            Coordinates.Add(MakeShared<FJsonValueNumber>(Coordinate));
        }
        Body->SetArrayField(TEXT("bbox"), Coordinates);
    }

    FString BodyText;
    const TSharedRef<TJsonWriter<>> Writer = TJsonWriterFactory<>::Create(&BodyText);
    if (!FJsonSerializer::Serialize(Body, Writer))
    {
        Completion(false, TEXT("Could not serialize TSM telemetry search request"));
        return;
    }

    const TSharedRef<TFunction<void(bool, const FString&)>> CompletionRef =
        MakeShared<TFunction<void(bool, const FString&)>>(MoveTemp(Completion));
    FHttpRequestRef Request = FHttpModule::Get().CreateRequest();
    Request->SetURL(BaseUrl + TEXT("/api/v1/telemetry/search/text"));
    Request->SetVerb(TEXT("POST"));
    Request->SetTimeout(30.0f);
    Request->SetHeader(TEXT("Accept"), TEXT("application/json"));
    Request->SetHeader(TEXT("Content-Type"), TEXT("application/json"));
    if (!BearerToken.IsEmpty())
    {
        Request->SetHeader(TEXT("Authorization"), TEXT("Bearer ") + BearerToken);
    }
    Request->SetContentAsString(BodyText);
    Request->OnProcessRequestComplete().BindLambda(
        [CompletionRef](FHttpRequestPtr CompletedRequest, FHttpResponsePtr Response, bool bWasSuccessful)
        {
            if (!bWasSuccessful || !Response.IsValid())
            {
                (*CompletionRef)(false, TEXT("TSM telemetry network request failed"));
                return;
            }
            if (Response->GetResponseCode() != 200)
            {
                (*CompletionRef)(
                    false,
                    FString::Printf(
                        TEXT("TSM telemetry API returned HTTP %d: %s"),
                        Response->GetResponseCode(),
                        *Response->GetContentAsString().Left(2048)
                    )
                );
                return;
            }
            const TArray<uint8>& ResponseBytes = Response->GetContent();
            if (ResponseBytes.IsEmpty() || ResponseBytes.Num() > 4 * 1024 * 1024)
            {
                (*CompletionRef)(false, TEXT("TSM telemetry API response size is invalid"));
                return;
            }
            const FString ResponseBody = Response->GetContentAsString();
            TSharedPtr<FJsonObject> ParsedResponse;
            const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(ResponseBody);
            if (!FJsonSerializer::Deserialize(Reader, ParsedResponse) ||
                !ParsedResponse.IsValid() ||
                !ParsedResponse->HasField(TEXT("results")))
            {
                (*CompletionRef)(false, TEXT("TSM telemetry API response does not match the search contract"));
                return;
            }
            (*CompletionRef)(true, ResponseBody);
        }
    );

    if (!Request->ProcessRequest())
    {
        (*CompletionRef)(false, TEXT("TSM telemetry HTTP request could not be started"));
    }
}
