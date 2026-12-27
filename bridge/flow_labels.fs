// Inline on a local labelActivity (prototype or instance). Never evaluate model code.
// FlexSim 27.0.4 uses one nameless row per assignment, with [name, value] cells.
int nativeLabel=0;
int managedLabel=0;
treenode labelVars=labelActivity.find(">variables");
treenode labelRows=labelActivity.find(">labels");
treenode labelKey=NULL;
treenode labelNumber=NULL;
if(labelVars && labelRows && labelRows.subnodes.length==1){
    treenode labelTarget=labelVars.find("assignTo");
    treenode labelDefaults=labelVars.find("includeDefaultLabels");
    treenode labelRow=labelRows.first;
    if(labelTarget && labelTarget.dataType==7 && labelTarget.subnodes.length==2
        && labelTarget.first.name=="type" && labelTarget.first.dataType==1 && labelTarget.first.value==11
        && labelTarget.last.name=="stringValue" && labelTarget.last.dataType==2 && labelTarget.last.value=="Entering"
        && !labelTarget.first.subnodes.length && !labelTarget.last.subnodes.length
        && labelDefaults && labelDefaults.dataType==1 && labelDefaults.value==0 && !labelDefaults.subnodes.length
        && labelRow.dataType==0 && !labelRow.name.length && labelRow.subnodes.length==2){
        labelKey=labelRow.first;
        labelNumber=labelRow.last;
        nativeLabel=labelKey.dataType==2 && !labelKey.name.length && !labelKey.subnodes.length
            && labelNumber.dataType==1 && !labelNumber.name.length && !labelNumber.subnodes.length
            && !switch_flexscript(labelKey,-1) && !switch_flexscript(labelNumber,-1)
            && !switch_cppfunc(labelKey,-1) && !switch_cppfunc(labelNumber,-1)
            && !switch_dllfunc(labelKey,-1) && !switch_dllfunc(labelNumber,-1);
        treenode stampLabel=labelVars.find("MCP_EnteringLabel_v1");
        if(nativeLabel && stampLabel && stampLabel.dataType==2 && stampLabel.subnodes.length==1
            && stampLabel.first.name=="constant" && stampLabel.first.dataType==1 && !stampLabel.first.subnodes.length
            && stampLabel.value==labelKey.value && stampLabel.first.value==labelNumber.value){
            string checkedName=labelKey.value;
            managedLabel=checkedName.length<=64 && checkedName.search(/^[A-Za-z_][A-Za-z0-9_]*$/)==1
                && checkedName.search(/[^A-Za-z0-9_]/)==-1 && !reservedTokenFields.includes("|"+checkedName.toLowerCase()+"|")
                && fabs(labelNumber.value)<=1e12;
        }
    }
}
