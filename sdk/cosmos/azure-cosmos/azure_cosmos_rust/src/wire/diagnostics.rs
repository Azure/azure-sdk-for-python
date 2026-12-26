// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Builds the diagnostics log summary.

use azure_data_cosmos_driver::diagnostics::DiagnosticsContext;
use std::sync::Arc;

/// Builds the summary text: the driver's summary, then
/// `transports=[pipeline/transport,...]` with one entry per kept attempt record,
/// then `regions=[...]` with each region the operation contacted, in order.
/// The driver may keep only some records, so the transport list can be shorter
/// than the attempt count.
pub(super) fn record_diagnostics(diagnostics: Arc<DiagnosticsContext>) -> String {
    let requests = diagnostics.requests();
    let mut summary = diagnostics.to_string();
    append_transport_summary(
        &mut summary,
        requests.iter().map(|request| {
            (
                request.pipeline_type().as_str(),
                request.transport_kind().as_str(),
            )
        }),
    );
    let regions = diagnostics.regions_contacted();
    append_region_summary(&mut summary, regions.iter().map(|region| region.as_str()));
    summary
}

/// Appends ` transports=[pipeline/transport,...]` to `summary`.
fn append_transport_summary<'a>(
    summary: &mut String,
    attempts: impl IntoIterator<Item = (&'a str, &'a str)>,
) {
    summary.push_str(" transports=[");
    for (index, (pipeline_type, transport_kind)) in attempts.into_iter().enumerate() {
        if index > 0 {
            summary.push(',');
        }
        summary.push_str(pipeline_type);
        summary.push('/');
        summary.push_str(transport_kind);
    }
    summary.push(']');
}

/// Appends ` regions=[region,...]` to `summary`.
fn append_region_summary<'a>(summary: &mut String, regions: impl IntoIterator<Item = &'a str>) {
    summary.push_str(" regions=[");
    for (index, region) in regions.into_iter().enumerate() {
        if index > 0 {
            summary.push(',');
        }
        summary.push_str(region);
    }
    summary.push(']');
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn summary_lists_transports_and_regions_in_order() {
        let mut summary = String::from("status=200");
        append_transport_summary(&mut summary, [("data_plane", "gateway")]);
        append_region_summary(&mut summary, ["West US 2", "East US"]);
        assert_eq!(
            summary,
            "status=200 transports=[data_plane/gateway] regions=[West US 2,East US]"
        );
    }

    #[test]
    fn summary_shows_empty_lists_when_nothing_was_recorded() {
        let mut summary = String::new();
        append_transport_summary(&mut summary, []);
        append_region_summary(&mut summary, []);
        assert_eq!(summary, " transports=[] regions=[]");
    }
}
