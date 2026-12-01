# Publishing development builds to the Azure Artifacts dev feed

To publish a Python SDK development build, queue the service pipeline from the
branch containing your changes and set `SetDevVersion=true`. Run the `Build`
and `Integration` stages. For packages whose artifact is configured with
`signBinaries: true`, also run the corresponding `Sign_<safeName>` stage.
Publication to the dev feed happens during `Integration`; skip the `Release`
stage, which is for PyPI releases.
