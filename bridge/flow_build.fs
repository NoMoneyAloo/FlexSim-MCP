    if(buildFlow){
        treenode flowFolder=toolsRoot.find("ProcessFlow");
        treenode graph=NULL;
        int flowCount=0;
        if(Model.time!=0)err="reset_required";
        if(flowFolder && err==""){
            for(int i=1;i<=flowFolder.subnodes.length;i++){
                treenode pf=flowFolder.subnodes[i];
                if(pf.name==targetName){graph=pf;flowCount++;}
            }
        }
        int newGraph=(op=="create_process_flow");
        int dropGraph=(op=="delete_process_flow");
        treenode graphClass=library().find("processflow/ProcessFlow");
        if(err=="" && (!targetName.length || !graphClass))err="unsupported_resource";
        if(err=="" && (newGraph || dropGraph)){
            int oldSize=0;
            if(flowFolder)oldSize=flowFolder.subnodes.length;
            if(oldSize!=req["flow_count"])err="flow_changed";
        }
        if(err=="" && newGraph){
            if(flowCount)err="duplicate_name";
            else{
                if(!flowFolder)flowFolder=toolsRoot.subnodes.assert("ProcessFlow");
                graph=createinstance(graphClass,flowFolder);
                if(!graph || graph.up!=flowFolder || classobject(graph)!=graphClass)err="create_failed";
                else{
                    graph.name=targetName;
                    treenode general=graph.find(">variables/type");
                    if(graph.name!=targetName || !general || general.value!=0
                        || flowFolder.subnodes.length!=req["flow_count"]+1)err="verification_failed";
                    // General flows own their single runtime instance. Creating the
                    // drawing alone leaves its activities inactive, even after Reset.
                    treenode owners=graph.find(">stats/instances");
                    if(err=="" && owners && !owners.subnodes.length)
                        function_s(graph,"attachObject",graph);
                    if(!owners || owners.subnodes.length!=1 || !owners.first.find("blockInstances")
                        || !owners.first.value || owners.first.value!=graph.find(">stored/1"))
                        err="verification_failed";
                }
            }
        }else if(err==""){
            if(!flowCount || !targetName.length)err="not_found";
            else if(flowCount!=1)err="ambiguous_name";
            else if(graph.dataType!=4 || !classobject(graph)
                || classobject(graph)!=graphClass)err="unsupported_resource";
            else if(graph.subnodes.length!=req["node_count"])err="flow_changed";
        }
        treenode activityLib=library().find("processflow/activities");
        if(err=="" && !activityLib)err="unsupported_activity";
        if(err=="" && dropGraph){
            // A DisplayBlock may own annotations even when no activities remain.
            treenode flowKind=graph.find(">variables/type");
            treenode display=graph.find(">stats/displayBlockRef");
            treenode connectors=graph.find(">stats/connectors");
            if(req["confirmed"]!=1)err="confirmation_required";
            else if(!flowKind || flowKind.value!=0)err="unsupported_resource";
            else if(!display || !display.value || !connectors || connectors.subnodes.length
                || graph.subnodes.length!=1 || graph.first!=display.value || graph.first.subnodes.length
                || !classobject(graph.first) || classobject(graph.first).name!="DisplayBlock")err="flow_not_empty";
            else{
                graph.destroy();
                if(flowFolder.subnodes.length!=req["flow_count"]-1)err="verification_failed";
            }
        }else if(err=="" && op=="delete_process_flow_activity"){
            int pos=req["node_id"];
            if(req["confirmed"]!=1)err="confirmation_required";
            else if(pos<1 || pos>graph.subnodes.length)err="not_found";
            else{
                treenode victim=graph.subnodes[pos];
                treenode proto=classobject(victim);
                treenode backLink=victim.find(">variables/prev");
                treenode forwardLink=victim.find(">variables/next");
                treenode incoming=victim.find(">connections/connectionsin");
                treenode outgoing=victim.find(">connections/connectionsout");
                treenode locks=victim.find(">variables/lockedToMe");
                treenode wireList=graph.find(">stats/connectors");
                if(victim.name!=key || !proto || proto.name!=req["node_type"])err="flow_changed";
                else if((proto!=activityLib.find("InterArrivalSource") && proto!=activityLib.find("Decide")
                    && proto!=activityLib.find("Delay") && proto!=activityLib.find("Sink")
                    && proto!=activityLib.find("CustomCode") && proto!=activityLib.find("AssignLabels"))
                    || !backLink || !forwardLink || !incoming || !outgoing || !wireList
                    || victim.subnodes.length || (locks && locks.subnodes.length))err="unsupported_activity";
                else if(backLink.value || forwardLink.value || incoming.subnodes.length || outgoing.subnodes.length)
                    err="connected_activity";
                if(err=="" && proto==activityLib.find("CustomCode")){
                    treenode existing=victim.find(">variables/codeNode");
                    if(!existing || existing.dataType!=2 || existing.subnodes.length || existing.value!="")
                        err="script_not_empty";
                }
                if(err=="" && proto==activityLib.find("AssignLabels")){
                    treenode labelActivity=victim;
                    // @flow_labels
                    if(!managedLabel)err="unsupported_activity";
                    else if(labelKey.value!=req["label_name"] || labelNumber.value!=req["label_value"])
                        err="flow_changed";
                }
                if(err==""){
                    for(int i=1;i<=graph.subnodes.length;i++){
                        if(i!=pos && graph.subnodes[i].name==key){err="ambiguous_name";break;}
                    }
                }
                if(err==""){
                    for(int i=1;i<=wireList.subnodes.length;i++){
                        treenode lineRef=wireList.subnodes[i];
                        treenode a=lineRef.find("fromBlock");
                        treenode b=lineRef.find("toBlock");
                        if(!a || !b || a.value==victim || b.value==victim){err="connected_activity";break;}
                    }
                }
                if(err==""){
                    victim.destroy();
                    if(graph.subnodes.length!=req["node_count"]-1)err="verification_failed";
                }
            }
        }else if(err=="" && op=="create_process_flow_activity"){
            // Only these Process Flow classes, never a 3D object or a caller-supplied path.
            treenode prototype=NULL;
            if(key=="InterArrivalSource")prototype=activityLib.find("InterArrivalSource");
            if(key=="Delay")prototype=activityLib.find("Delay");
            if(key=="CustomCode")prototype=activityLib.find("CustomCode");
            if(key=="AssignLabels")prototype=activityLib.find("AssignLabels");
            if(key=="Decide")prototype=activityLib.find("Decide");
            if(key=="Sink")prototype=activityLib.find("Sink");
            Variant xPos=req["x"];
            Variant yPos=req["y"];
            Variant duration=req["delay"];
            Variant interval=req["inter_arrival_time"];
            Variant initial=req["arrival_at_time_zero"];
            Variant branch=req["decision_port"];
            int labelRouting=req.find("decision_label") || req.find("decision_value");
            int literalAssignment=req.find("label_name") || req.find("label_value");
            Variant cutTime=req["decision_time"];
            Variant labelArg=req["label_name"];
            Variant valueArg=req["label_value"];
            if(!prototype || prototype.dataType!=4)err="unsupported_activity";
            else if(!otherName.length || xPos.type!=VAR_TYPE_NUMBER || yPos.type!=VAR_TYPE_NUMBER
                || fabs(xPos)>1000000 || fabs(yPos)>1000000)err="invalid_input";
            else if(key=="Decide" && (branch.type!=VAR_TYPE_NUMBER || (branch!=1 && branch!=2)
                || (cutTime.type==VAR_TYPE_NUMBER && (cutTime<1 || cutTime>1e9 || floor(cutTime)!=cutTime))))
                err="invalid_input";
            else if(key=="Delay" && (duration.type!=VAR_TYPE_NUMBER || duration<0 || duration>1e12))
                err="invalid_input";
            else if(key=="InterArrivalSource" && (interval.type!=VAR_TYPE_NUMBER || interval<=0
                || interval>1e12 || initial.type!=VAR_TYPE_NUMBER || (initial!=0 && initial!=1)))err="invalid_input";
            if(err=="" && ((literalAssignment && key!="AssignLabels")
                || (labelRouting && (key!="Decide" || cutTime.type==VAR_TYPE_NUMBER))))err="invalid_input";
            if(err=="" && key=="AssignLabels"){
                treenode labelActivity=prototype;
                // @flow_labels
                if(!nativeLabel || labelVars.find("MCP_EnteringLabel_v1"))err="unsupported_activity";
            }
            if(err=="" && labelRouting){
                labelArg=req["decision_label"];
                valueArg=req["decision_value"];
            }
            if(err=="" && (key=="AssignLabels" || labelRouting)){
                if(labelArg.type!=VAR_TYPE_STRING || valueArg.type!=VAR_TYPE_NUMBER
                    || fabs(valueArg)>1e12)err="invalid_input";
                else{
                    string requestedName=labelArg;
                    if(requestedName.length>64 || requestedName.search(/^[A-Za-z_][A-Za-z0-9_]*$/)!=1
                        || requestedName.search(/[^A-Za-z0-9_]/)!=-1
                        || reservedTokenFields.includes("|"+requestedName.toLowerCase()+"|"))err="invalid_input";
                }
            }
            for(int i=1;i<=graph.subnodes.length;i++){
                if(graph.subnodes[i].name==otherName)err="duplicate_name";
            }
            if(err==""){
                Object added=createinstance(prototype,graph);
                if(!added || added.up!=graph || classobject(added)!=prototype)err="create_failed";
                else{
                    added.name=otherName;
                    added.setLocation(xPos,yPos,0);
                    if(key=="AssignLabels"){
                        treenode labelActivity=added;
                        // @flow_labels
                        if(!nativeLabel || labelVars.find("MCP_EnteringLabel_v1"))err="unsupported_activity";
                        else{
                            // Keep the native literal cell types. The marker lives outside the
                            // assignment rows so it can never become a second Token label.
                            labelKey.value=labelArg;
                            labelNumber.value=valueArg;
                            treenode signatureLabel=labelVars.subnodes.assert("MCP_EnteringLabel_v1",labelArg);
                            if(!signatureLabel || !signatureLabel.subnodes.assert("constant",valueArg)
                                || labelKey.value!=labelArg || labelNumber.value!=valueArg)err="verification_failed";
                        }
                        if(err!="")added.destroy();
                    }else if(key=="CustomCode"){
                        treenode emptyCode=added.find(">variables/codeNode");
                        if(!emptyCode || emptyCode.dataType!=2 || emptyCode.subnodes.length)err="unsupported_activity";
                        else{
                            emptyCode.value="";
                            switch_flexscript(emptyCode,1);
                            buildnodeflexscript(emptyCode);
                        }
                    }else if(key=="Decide"){
                        treenode choice=added.find(">variables/decision");
                        if(!choice || choice.dataType!=1 || choice.subnodes.length)err="unsupported_activity";
                        else if(labelRouting){
                            choice.value=labelDecisionCode;
                            choice.subnodes.assert("mcpLabel",labelArg);
                            choice.subnodes.assert("mcpValue",valueArg);
                            choice.subnodes.assert("mcpPort",branch);
                            switch_flexscript(choice,1);
                            buildnodeflexscript(choice);
                        }
                        else if(cutTime.type==VAR_TYPE_NUMBER){
                            // Fixed syntax, no expression strings from clients.
                            string rule="return Model.time < "+string.fromNum(cutTime,0);
                            if(branch==1)rule+=" ? 1 : 2;";
                            else rule+=" ? 2 : 1;";
                            choice.value=rule;
                            choice.subnodes.assert("mcpTime",cutTime);
                            switch_flexscript(choice,1);
                            buildnodeflexscript(choice);
                        }else choice.value=branch;
                    }else if(key=="Delay"){
                        treenode delayValue=added.find(">variables/delayTimeNode");
                        if(!delayValue)err="unsupported_delay";
                        else delayValue.value=duration;
                    }else if(key=="InterArrivalSource"){
                        treenode period=added.find(">variables/interArrivalTime");
                        treenode atZero=added.find(">variables/arrivalAtTimeZero");
                        if(!period || !atZero)err="unsupported_activity";
                        else{
                            period.value=interval;
                            atZero.value=initial;
                        }
                    }
                    if(err=="" && (added.name!=otherName || added.rank!=req["node_count"]+1))err="verification_failed";
                }
            }
        }else if(err=="" && linkFlow){
            // @flow_links
        }
    }
    else
