// Compiled once on a transient VIEW node. Only named operations accept data.
string folder = "__FOLDER__/";
if (getrunstate(1) || !fileexists(folder+"request.json")) return 0;
if (!fileopen(folder+"request.json","r")) return 0;
string line = filereadline();
fileclose();
if (!line.length) return 0;
Map req = JSON.parse(line);
if (req["session"] != "__SESSION__") return 0;
// Scope the state to this session and never assert children on views().
treenode scope=views().find("standardviews/FlexSimMCP___SESSION__");
if(!scope)return 0;
treenode meta=scope.subnodes.assert("state");
treenode last = meta.subnodes.assert("seq",0);
double seq = req["seq"];
if (seq <= last.value) return 0;
last.value = seq;
Map result;
result["id"] = req["id"];
result["session"] = "__SESSION__";
string op = req["op"];
string targetName = req["name"];
string otherName = req["other"];
string key = req["key"];
string err = "";
treenode marker = meta.subnodes.assert("marker");
treenode pathTag = meta.subnodes.assert("path","");
treenode revision = meta.subnodes.assert("generation",0);
treenode toolsRoot = Model.find("Tools");
if (marker.value != toolsRoot || pathTag.value != currentfile()) {
    marker.value = toolsRoot;
    pathTag.value = currentfile();
    revision.value += 1;
}
result["generation"] = revision.value;
if (realtime(0) > req["expires"]) err = "expired";
else if (op != "hello" && revision.value != req["generation"]) err = "model_changed";
else if (!toolsRoot) err = "no_active_model";
result["bridge_version"]=11;
result["bridge_build"]="0.4.0";
// Public Token members in the 27.0.4 FlexScript API, case-insensitive.
string reservedTokenFields="|activity|childrank|children|entrytime|id|instance|labels|labelproperties|parent|processflow|name|stopcount|color|release|setcolor|setshape|stop|resume|byid|create|";
// Identical compiled program for every numeric comparison. Parameters stay in
// typed data nodes, never in source text. A missing label must not be asserted.
string labelDecisionCode="Token incomingToken=param(3);"
    +"treenode ruleNode=incomingToken.activity.find(\">variables/decision\");"
    +"string lookupName=ruleNode.find(\"mcpLabel\").value;"
    +"int matchPort=ruleNode.find(\"mcpPort\").value;"
    +"treenode entryNode=incomingToken.labels[lookupName];"
    +"if(entryNode && entryNode.dataType==1 && entryNode.value==ruleNode.find(\"mcpValue\").value)return matchPort;"
    +"return 3-matchPort;";
int scriptRead=(op=="list_scripts" || op=="read_script");
int scriptWrite=(op=="preview_script" || op=="write_script");
int linkFlow=(op=="connect_process_flow_activities" || op=="disconnect_process_flow_activities"
    || op=="reconnect_process_flow_activities");
int buildFlow=(linkFlow || op=="create_process_flow" || op=="delete_process_flow"
    || op=="create_process_flow_activity" || op=="delete_process_flow_activity");
int editFlow=(op=="rename_process_flow" || op=="rename_process_flow_node" || op=="set_process_flow_delay" || op=="swap_process_flow_outputs");
int editResource=(scriptWrite || buildFlow || editFlow || op=="create_global_list" || op=="rename_global_list" || op=="rename_group" || op=="set_model_parameter" || op=="create_group" || op=="add_group_member" || op=="remove_group_member" || op=="push_list_entry" || op=="remove_list_entry");
int inspectOp=(scriptRead || op=="set_model_parameter" || op=="inspect_parameters" || op=="inspect_groups" || op=="inspect_lists" || op=="inspect_flows");
int tableOp=(op=="tables" || op=="read_table" || op=="create_table" || op=="write_table");
int readOnly = !editResource && (op=="storage_contents" || op=="geometry" || op=="layout_read" || inspectOp || op=="get_schedule" || op=="preview_remove" || op=="library" || op=="agv_status" || op=="hello" || op=="status" || op=="list" || op=="stats" || op=="tables" || op=="read_table");
int control = (op=="layout_read" || op=="layout_set" || op=="guideway_create" || editResource || inspectOp || op=="job_shop" || op=="agv_grid" || op=="agv_status" || op=="preview_remove" || op=="remove" || op=="library" || tableOp || op=="check_model" || op=="backup" || op=="stop" || op=="reset" || op=="go" || op=="until" || op=="stop_time");
if (!readOnly && op!="stop" && getrunstate()) err="simulation_running";
Object obj = NULL;
Object other = NULL;
int matches = 0;
int otherMatches = 0;
if (err=="" && !control && op!="hello" && op!="status") {
    for(int k=1;k<=model().subnodes.length;k++){
        treenode candidate=model().subnodes[k];
        if(targetName!="" && candidate.name==targetName){
            matches++;
            if(candidate.dataType==4)obj=candidate;
            else err="unsupported_object";
        }
        if(otherName!="" && candidate.name==otherName){
            otherMatches++;
            if(candidate.dataType==4)other=candidate;
            else err="unsupported_object";
        }
    }
    if(matches>1 || (otherName!="" && otherMatches>1)) err="ambiguous_name";
    if(op=="create" && matches) err="duplicate_name";
    if(op=="rename" && otherMatches) err="duplicate_name";
    if(op!="create" && targetName!="" && !matches) err="not_found";
    if((op=="connect" || op=="disconnect") && !otherMatches) err="not_found";
    if(obj && obj.name=="FlexsimModelFloor")err="unsupported_object";
    if(other && other.name=="FlexsimModelFloor")err="unsupported_object";
}
string kind="";
if(err=="" && obj && classobject(obj)) kind=classobject(obj).name;
int standard = (kind=="Source" || kind=="Queue" || kind=="Processor" || kind=="Sink");
if(err=="" && !readOnly && !control && op!="create" && !standard){
    if((op!="move" && op!="rename") || !obj || !classobject(obj))err="unsupported_object";
    else {
        string libPath=classobject(obj).getPath();
        if(!(__MOVE_PATHS__))err="unsupported_object";
    }
}
if(err=="" && (op=="job_shop" || op=="agv_grid")){
    treenode globals=toolsRoot.find("GlobalTables");
    if(model().subnodes.length!=2 || !Model.find("FlexsimModelFloor") || (globals && globals.subnodes.length))
        err="requires_empty_model";
    else if(Model.time!=0 || Model.warmupTime!=0 || getmodelunit(TIME_MULTIPLE)!=1)
        err="requires_zero_time_seconds_no_warmup";
}
if(err=="" && op=="write_table" && (targetName=="CycleStats" || targetName=="MCP_Route")){
    for(int i=1;i<=model().subnodes.length;i++){
        treenode managed=model().subnodes[i];
        if(managed.dataType==4 && managed.find(">labels/MCP_SourceExit"))err="managed_table";
    }
}
if(err==""){
    // @operations
    if(op=="check_model")fscheckall(model());
    else if(op=="backup"){
        string fileName="backup_"+string.fromNum(seq,0)+".fsm";
        if(fileexists(folder+fileName))err="backup_exists";
        else{
            savebyname(model(),folder+fileName);
            if(fileexists(folder+fileName))result["backup"]=fileName;
            else err="backup_failed";
        }
    }
    else if(tableOp){
        treenode groupNode=toolsRoot.find("GlobalTables");
        Array names=[];
        int tableMatches=0;
        if(groupNode){
            for(int j=1;j<=groupNode.subnodes.length;j++){
                treenode itemNode=groupNode.subnodes[j];
                names.push(itemNode.name);
                if(itemNode.name==targetName)tableMatches++;
            }
        }
        if(op=="tables")result["tables"]=names;
        else{
            if(op=="create_table"){
                int nr=req["rows"];
                int nc=req["cols"];
                if(tableMatches)err="duplicate_table";
                else if(nr<1 || nr>100 || nc<1 || nc>50 || nr*nc>400)err="invalid_shape";
                else{
                    treenode newTable=Tools.create("GlobalTable");
                    newTable.name=targetName;
                    if(newTable.name!=targetName)err="table_name_changed";
                    else{
                        Table newData=Table(targetName);
                        newData.setSize(nr,nc);
                    }
                }
            }else if(tableMatches!=1)err="table_missing_or_ambiguous";
            if(err=="" && !Tools.get("GlobalTable",targetName))err="not_global_table";
            if(err==""){
                Table grid=Table(targetName);
                int nr=grid.numRows;
                int nc=grid.numCols;
                if(nr<1 || nr>100 || nc<1 || nc>50 || nr*nc>400)err="unsupported_shape";
                Array rowNames=[];
                Array columnNames=[];
                Array matrix=[];
                if(err==""){
                    for(int col=1;col<=nc;col++)columnNames.push(grid.getColHeader(col));
                    for(int r=1;r<=nr;r++){
                        rowNames.push(grid.getRowHeader(r));
                        Array cells=[];
                        for(int col=1;col<=nc;col++){
                            treenode cn=grid.cell(r,col);
                            if((cn.dataType!=1 && cn.dataType!=2) || switch_flexscript(cn,-1) || switch_cppfunc(cn,-1) || cn.subnodes.length){
                                err="unsupported_table_data";
                                break;
                            }
                            cells.push(cn.value);
                        }
                        if(err!="")break;
                        matrix.push(cells);
                    }
                }
                if(err=="" && op=="write_table"){
                    Array dataRows=req["values"];
                    Array rh=req["row_headers"];
                    Array ch=req["column_headers"];
                    if(dataRows.length!=nr || rh.length!=nr || ch.length!=nc)err="invalid_shape";
                    if(err=="" && JSON.stringify([matrix,rowNames,columnNames])!=JSON.stringify(req["prior"]))err="table_changed";
                    if(err==""){
                        for(int r=1;r<=nr;r++){
                            Array cells=dataRows[r];
                            if(cells.length!=nc){err="invalid_shape";break;}
                        }
                    }
                    if(err==""){
                        for(int col=1;col<=nc;col++)if(ch[col]!=columnNames[col])grid.setColHeader(col,ch[col]);
                        for(int r=1;r<=nr;r++){
                            if(rh[r]!=rowNames[r])grid.setRowHeader(r,rh[r]);
                            Array cells=dataRows[r];
                            for(int col=1;col<=nc;col++)grid[r][col]=cells[col];
                        }
                    }
                }else if(err==""){
                    result["name"]=targetName;
                    result["rows"]=nr;
                    result["cols"]=nc;
                    result["row_headers"]=rowNames;
                    result["column_headers"]=columnNames;
                    result["values"]=matrix;
                }
            }
        }
    }
    else if(op=="create"){
        string cls=req["kind"];
        if(!(__CREATE_KEYS__)) err="unsupported_class";
        else {
            Object made=Object.create(cls);
            if(!made || !classobject(made))err="create_failed";
            else{
                made.name=targetName;
                if(cls=="AGV::StraightPath" || cls=="AGV::CurvedPath"){
                    made.setProperty("StartLocation",Vec3(req["x"],req["y"],req["z"]));
                    double rise=(cls=="AGV::CurvedPath" ? 4 : 0);
                    made.setProperty("EndLocation",Vec3(req["x"]+4,req["y"]+rise,req["z"]));
                    if(rise)made.setLocation(req["x"],req["y"],req["z"]);
                    function_s(made,"refreshAllPathLinks");
                }else if(cls=="AGV::ControlPoint")made.setProperty("Location",Vec3(req["x"],req["y"],req["z"]));
                else made.setLocation(req["x"],req["y"],req["z"]);
                result["actual_name"]=made.name;
            }
        }
    }
    else if(op=="move")obj.setLocation(req["x"],req["y"],req["z"]);
    else if(op=="rename"){obj.name=otherName; result["actual_name"]=obj.name;}
    else if(op=="property"){
        Variant val=req["value"];
        int supported=((kind=="Source" && (key=="InterArrivalTime" || key=="TimeZeroArrival")) ||
           (kind=="Processor" && (key=="ProcessTime" || key=="SetupTime")) ||
           ((kind=="Queue" || kind=="Processor") && key=="MaxContent") ||
           (kind!="Sink" && (key=="SendToPort" || key=="UseTransport")));
        if(!supported || val.type!=VAR_TYPE_NUMBER || val<0 || (key=="InterArrivalTime" && val<=0) ||
            (key=="MaxContent" && val<1))err="invalid_property";
        else{
            result["previous"]=obj.getProperty(key);
            obj.setProperty(key,val);
            result["actual"]=obj.getProperty(key);
        }
    }
    else if(op=="connect" || op=="disconnect"){
        int exists=0;
        for(int j=1;j<=obj.outObjects.length;j++)if(obj.outObjects[j]==other)exists++;
        if(!other || !classobject(other) || obj==other || kind=="Sink")err="invalid_connection";
        else if(classobject(other).name!="Queue" && classobject(other).name!="Processor" && classobject(other).name!="Sink")err="invalid_connection";
        else if(op=="connect"){
            if(exists)err="duplicate_connection";
            else contextdragconnection(obj,other,"A");
        }else{
            if(exists!=1)err="connection_missing_or_ambiguous";
            else contextdragconnection(obj,other,"Q");
        }
    }
    else if(op=="new_label" || op=="set_label" || op=="del_label"){
        treenode lab=obj.labels[key];
        if(key=="MCP_SourceExit" || key=="MCP_SinkEntry" || key=="MCP_GridSupply" || key=="MCP_StopMarker" ||
           key=="MCP_AtPoint" || key=="MCP_AtSpeed" || key=="MCP_AtTime" || key=="GridDispatch")err="managed_label";
        else if(op=="new_label" && lab)err="duplicate_label";
        else if(op!="new_label" && !lab)err="label_not_found";
        else if(lab && (switch_flexscript(lab,-1) || lab.subnodes.length || (lab.dataType!=1 && lab.dataType!=2)))err="unsupported_label";
        else if(op=="del_label")lab.destroy();
        else obj.labels.assert(key).value=req["value"];
    }
    else if(op=="reset") resetmodel();
    else if(op=="stop"){updatestates();stop();}
    else if(op=="until" || op=="go" || op=="stop_time"){
        if(op!="go" && req["time"]<=Model.time)err="target_must_be_future";
        else{
            if(op!="go")stoptime(req["time"]);
            if(op!="stop_time"){
                if(req["speed"]>0)runspeed(req["speed"]);
                go();
            }
        }
    }
    else if(!readOnly) err="unknown_operation";
    if(!readOnly) repaintall();
}
if(err=="" && (op=="list" || op=="stats")){
    Array rows=[];
    int count=0;
    int offset=req["offset"];
    int limit=req["limit"];
    for(int j=1;j<=model().subnodes.length;j++){
        treenode n=model().subnodes[j];
        if(n==toolsRoot || n.name=="FlexsimModelFloor" || n.dataType!=4)continue;
        if(targetName!="" && targetName!=n.name)continue;
        Object o=n;
        string typeName="Unknown";
        treenode classNode=classobject(o);
        if(classNode) typeName=classNode.name;
        int fixedType=(typeName=="Processor" || typeName=="Source" || typeName=="Queue" || typeName=="Sink");
        if(op=="stats" && !fixedType)continue;
        count++;
        if(count<=offset || rows.length>=limit)continue;
        Map row;
        row["name"]=o.name;
        row["type"]=typeName;
        if(classNode)row["class_path"]=classNode.getPath();
        row["path"]=o.getPath();
        if(op=="list"){
            row["position"]=[o.location.x,o.location.y,o.location.z];
            Array inputs=[];
            Array outputs=[];
            for(int r=1;r<=o.inObjects.length;r++){
                Object peer=o.inObjects[r];
                if(peer)inputs.push([r,peer.name,ipopno(o,r)]);
            }
            for(int r=1;r<=o.outObjects.length;r++){
                Object peer=o.outObjects[r];
                if(peer)outputs.push([r,peer.name,opipno(o,r)]);
            }
            row["inputs"]=inputs;
            row["outputs"]=outputs;
            Map props;
            if(typeName=="Processor"){
                props["ProcessTime"]=o.getProperty("ProcessTime");
                props["SetupTime"]=o.getProperty("SetupTime");
            }
            if(typeName=="Source"){
                props["InterArrivalTime"]=o.getProperty("InterArrivalTime");
                props["TimeZeroArrival"]=o.getProperty("TimeZeroArrival");
                props["ArrivalStyle"]=o.getProperty("ArrivalStyle");
            }
            if(typeName=="Queue" || typeName=="Processor")props["MaxContent"]=o.getProperty("MaxContent");
            if(fixedType && typeName!="Sink"){
                props["UseTransport"]=o.getProperty("UseTransport");
                props["SendToPort"]=o.getProperty("SendToPort");
            }
            row["properties"]=props;
            Map labels;
            treenode labRoot=o.find(">labels");
            if(labRoot){
                for(int r=1;r<=labRoot.subnodes.length;r++){
                    treenode entry=labRoot.subnodes[r];
                    Variant contentVal=entry.value;
                    if(contentVal.type==VAR_TYPE_NUMBER || contentVal.type==VAR_TYPE_STRING) labels[entry.name]=contentVal;
                    else labels[entry.name]=nullvar;
                }
            }
            row["labels"]=labels;
        }
        else{
            row["input"]=o.stats.input.value;
            row["output"]=o.stats.output.value;
            row["content"]=o.stats.content.value;
            row["maximum_content"]=o.stats.content.maximum;
            row["average_content"]=o.stats.content.average;
            row["staytime_count"]=o.stats.staytime.count;
            if(o.stats.staytime.count>0)row["average_staytime"]=o.stats.staytime.average;
            row["age"]=o.stats.input.age;
            row["last_reset"]=o.stats.input.lastResetTime;
            if(typeName=="Processor"){
                TrackedVariable st=o.stats.state();
                row["age"]=st.age;
                row["last_reset"]=st.lastResetTime;
                Map states;
                states["processing"]=st.getTotalTimeAt(STATE_PROCESSING);
                states["idle"]=st.getTotalTimeAt(STATE_IDLE);
                states["blocked"]=st.getTotalTimeAt(STATE_BLOCKED);
                states["setup"]=st.getTotalTimeAt(STATE_SETUP);
                states["waiting_operator"]=st.getTotalTimeAt(STATE_WAITING_FOR_OPERATOR);
                states["waiting_transport"]=st.getTotalTimeAt(STATE_WAITING_FOR_TRANSPORT);
                row["states"]=states;
            }
        }
        rows.push(row);
    }
    result["objects"]=rows;
    result["total"]=count;
    if(!count && targetName!="")err="unsupported_object";
}
result["error"]=err;
result["model"]=model().name;
result["path"]=currentfile();
result["running"]=getrunstate();
result["time"]=Model.time;
result["pending_events"]=eventqty();
result["unit"]=getmodelunit(TIME_NAME);
result["seconds_per_unit"]=getmodelunit(TIME_MULTIPLE);
result["warmup"]=Model.warmupTime;
result["statistical_time"]=Model.statisticalTime;
result["stop_time"]=stoptime(-1);
result["next_stop"]=Model.nextStopTime;
string outputText=JSON.stringify(result);
if(fileopen(folder+"response.json","w")){
    fpt(outputText);
    fileclose();
}
return 0;
