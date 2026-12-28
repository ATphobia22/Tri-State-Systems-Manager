#pragma once

#include "CoreMinimal.h"

struct FTSMTelemetrySearchOptions
{
    FString Query;
    FString GaugeId;
    FString Since;
    FString Until;
    TArray<double> BoundingBox;
    FString SpatialLayer;
    int32 K = 32;
    int32 MaxCandidates = 50000;
};

class TSMTELEMETRY_API FTSMTelemetryClient
{
public:
    bool Configure(const FString& InBaseUrl, const FString& InBearerToken = FString());
    bool IsConfigured() const;
    void Search(
        const FTSMTelemetrySearchOptions& Options,
        TFunction<void(bool, const FString&)> Completion
    ) const;

private:
    bool ValidateOptions(const FTSMTelemetrySearchOptions& Options) const;

    FString BaseUrl;
    FString BearerToken;
};
