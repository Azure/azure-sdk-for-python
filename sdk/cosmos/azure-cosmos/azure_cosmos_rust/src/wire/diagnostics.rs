// Copyright (c) Microsoft Corporation. All rights reserved.
// Licensed under the MIT License.

//! Builds the diagnostics log summary.

use azure_data_cosmos_driver::diagnostics::DiagnosticsContext;
use std::sync::Arc;

/// Builds the summary text: the driver's summary plus
/// `transports=[pipeline/transport,...]`, one entry per kept attempt record.
/// The driver may keep only some records, so the list can be shorter than the
/// attempt count.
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
