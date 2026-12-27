    if(scriptRead || scriptWrite){
        // Resolve literal names and enumerate the direct fields of native classes only.
        // Never interpret a caller-supplied string as a tree path or event function.
        int byFlow=req["scope"]=="flow";
        int listing=op=="list_scripts";
        int staging=op=="preview_script";
        int requestedId=req["node_id"];
        treenode parentNode=model();
        if(byFlow)parentNode=toolsRoot.find("ProcessFlow");
        treenode target=NULL;
        int hits=0;
        if(scriptWrite && Model.time!=0)err="reset_required";
        if(!byFlow && req["scope"]!="object")err="invalid_target";
        if(parentNode && err==""){
            for(int ix=1;ix<=parentNode.subnodes.length;ix++){
                treenode n=parentNode.subnodes[ix];
                if(n.name==targetName){hits++;target=n;}
            }
        }
        if(err==""){
            if(!hits || !targetName.length)err="not_found";
            else if(hits!=1)err="ambiguous_name";
            else if(target.dataType!=4 || !classobject(target))err="unsupported_object";
            else if(byFlow && classobject(target)!=library().find("processflow/ProcessFlow"))err="unsupported_resource";
            else if(byFlow && !listing && (requestedId<1 || requestedId>target.subnodes.length
                || target.subnodes[requestedId].name!=otherName))err="flow_changed";
            else if(!byFlow && (requestedId || otherName.length))err="invalid_target";
        }
        int pageStart=req["offset"];
        int pageSize=req["limit"];
        if(listing && (pageStart<0 || pageSize<1 || pageSize>100))err="invalid_page";
        Array page=[];
        int total=0;
        int bound=1;
        if(byFlow && err=="")bound=target.subnodes.length;
        treenode ownerNode=NULL;
        treenode cell=NULL;
        string ownerKind="";
        string originalKind="";
        Variant original=nullvar;
        int isEvent=0;
        for(int row=1;row<=bound && err=="";row++){
            treenode holder=target;
            if(byFlow){
                if(!listing && requestedId!=row)continue;
                holder=target.subnodes[row];
            }
            if(holder.dataType!=4 || !classobject(holder))continue;
            treenode cls=classobject(holder);
            string className=cls.name;
            treenode vars=holder.find(">variables");
            if(!vars)continue;
            Array names=[];
            Array nodes=[];
            Array events=[];
            if(byFlow){
                if(cls.up!=library().find("processflow/activities"))continue;
                if(className=="CustomCode"){
                    names.push("Code");nodes.push(vars.find("codeNode"));
                }else if(className=="Delay"){
                    names.push("DelayTime");nodes.push(vars.find("delayTimeNode"));
                }else if(className=="Decide"){
                    names.push("Decision");nodes.push(vars.find("decision"));
                }else if(className=="InterArrivalSource"){
                    names.push("InterArrivalTime");nodes.push(vars.find("interArrivalTime"));
                }
            }else{
                int core=(className=="Source" || className=="Queue" || className=="Processor" || className=="Sink")
                    && cls.up==library().find("fixedresources");
                if(!core && cls!=library().find("taskexecuters/TaskExecuter") && cls!=library().find("VisualTool")){
                    err="unsupported_object";break;
                }
                if(cls==library().find("taskexecuters/TaskExecuter"))events=["OnReset"];
                if(core){
                    if(className!="Sink"){
                        names.push("SendToPort");nodes.push(vars.find("sendtoport"));
                    }
                    if(className=="Source"){
                        names.push("InterArrivalTime");nodes.push(vars.find("interarrivaltime"));
                    }
                    if(className=="Processor"){
                        names.push("ProcessTime");nodes.push(vars.find("cycletime"));
                        names.push("SetupTime");nodes.push(vars.find("setuptime"));
                    }
                    events=["OnReset","OnMessage"];
                    if(className!="Source")events.push("OnEntry");
                    if(className!="Sink")events.push("OnExit");
                    if(className=="Source")events.push("OnCreation");
                    if(className=="Processor"){events.push("OnProcessFinish");events.push("OnSetupFinish");}
                }
            }
            // Expose existing, single-value FlexScript variables without creating any.
            for(int v=1;v<=vars.subnodes.length;v++){
                treenode itemVar=vars.subnodes[v];
                if(itemVar.dataType!=2 || itemVar.subnodes.length || !switch_flexscript(itemVar,-1)
                    || !itemVar.name.length)continue;
                int known=0;
                for(int k=1;k<=nodes.length;k++){
                    if(nodes[k]==itemVar || names[k]==itemVar.name){known=1;break;}
                }
                if(!known && events.length){
                    for(int k=1;k<=events.length;k++){
                        if(function_s(holder,"getEvent",events[k])==itemVar){known=1;break;}
                    }
                }
                if(!known){names.push(itemVar.name);nodes.push(itemVar);}
            }
            int ordinary=nodes.length;
            for(int e=1;e<=events.length;e++){
                string eventKey=events[e];
                names.push(eventKey);
                nodes.push(function_s(holder,"getEvent",eventKey));
            }
            for(int col=1;col<=names.length;col++){
                string field=names[col];
                if(!listing && key!=field)continue;
                treenode candidate=nodes[col];
                int eventSlot=col>ordinary;
                string valueKind="missing";
                if(!candidate && !eventSlot)continue;
                if(candidate){
                    if(candidate.up!=vars || candidate.subnodes.length || switch_cppfunc(candidate,-1)
                        || switch_dllfunc(candidate,-1) || switch_protected(candidate,-1))continue;
                    if(candidate.dataType==2 && switch_flexscript(candidate,-1))valueKind="script";
                    else if(!eventSlot && candidate.dataType==1)valueKind="number";
                    else continue;
                }
                total++;
                if(listing){
                    if(total>pageStart && page.length<pageSize){
                        Map record;
                        record["property_name"]=field;
                        record["owner_type"]=className;
                        record["kind"]=valueKind;
                        record["trigger"]=eventSlot;
                        if(byFlow){
                            record["node_id"]=row;
                            record["expected_name"]=holder.name;
                        }
                        page.push(record);
                    }
                }else{
                    ownerNode=holder;
                    ownerKind=className;
                    cell=candidate;
                    isEvent=eventSlot;
                    originalKind=valueKind;
                    if(cell)original=cell.value;
                }
            }
        }
        result["name"]=targetName;
        result["scope"]=req["scope"];
        if(err=="" && listing){
            result["items"]=page;
            result["total"]=total;
        }else if(err==""){
            if(total!=1)err="unsupported_script";
            else{
                result["node_id"]=requestedId;
                result["expected_name"]=otherName;
                result["owner_type"]=ownerKind;
                result["property_name"]=key;
                result["kind"]=originalKind;
                result["toggled"]=0;
                if(cell)result["toggled"]=switch_flexscript(cell,-1);
                result["value"]=original;
            }
        }
        if(scriptWrite && err==""){
            // The session holds one short-lived plan with live owner and field references.
            // No path, executable string or formula is accepted by the commit operation.
            string ticket=req["ticket"];
            treenode plan=meta.subnodes.assert("scriptPlan");
            if(ticket.length!=32)err="invalid_preview";
            else if(staging){
                plan.value="";
                Variant desired=req["value"];
                string desiredKind=req["desired_kind"];
                int valid=0;
                if(desiredKind=="number" && !isEvent && desired.type==VAR_TYPE_NUMBER)valid=1;
                else if(desiredKind=="missing" && isEvent)valid=1;
                else if(desiredKind=="script" && desired.type==VAR_TYPE_STRING){
                    string proposed=desired;
                    if(proposed.length>24000)err="request_too_large";
                    else{
                        // The native build status is always zero in this release. A private
                        // node must successfully parse the entire text to return the leading
                        // constant. The candidate body is unreachable, even for event code.
                        treenode checkNode=meta.subnodes.assert("syntaxProbe");
                        checkNode.value="return 87343;\n"+proposed;
                        switch_flexscript(checkNode,1);
                        buildnodeflexscript(checkNode);
                        Variant verdict=checkNode.evaluate();
                        valid=verdict.type==VAR_TYPE_NUMBER && verdict==87343;
                        checkNode.destroy();
                    }
                }else err="invalid_input";
                result["valid"]=valid;
                if(valid && err==""){
                    Array staged=[ticket,realtime(0)+600,revision.value,ownerNode,cell,
                        targetName,key,otherName,requestedId,originalKind,original,desiredKind,desired,req["desired_toggle"],result["toggled"]];
                    plan.value=staged;
                }
            }else if(req["confirmed"]!=1)err="confirmation_required";
            else{
                Variant pending=plan.value;
                if(pending.type!=VAR_TYPE_ARRAY)err="invalid_preview";
                else{
                    Array staged=pending;
                    if(staged.length!=15 || staged[1]!=ticket)err="invalid_preview";
                    else{
                        plan.value="";
                        if(realtime(0)>=staged[2] || revision.value!=staged[3])err="invalid_preview";
                        else if(ownerNode!=staged[4] || cell!=staged[5] || targetName!=staged[6]
                            || key!=staged[7] || otherName!=staged[8] || requestedId!=staged[9]
                            || originalKind!=staged[10] || result["toggled"]!=staged[15] || (cell && original!=staged[11]))err="script_changed";
                        else{
                            string desiredKind=staged[12];
                            Variant desired=staged[13];
                            if(desiredKind=="missing" && isEvent && cell){
                                // Restore a formerly absent event, not a blank override.
                                if(switch_activelisteners(cell,-1))err="active_listeners";
                                else{
                                    // FlexSim caches event pointers. Refresh them before a
                                    // later allocation can reuse the removed trigger's slot.
                                    cell.destroy();
                                    rebindobjectattributes(ownerNode);
                                    treenode remaining=function_s(ownerNode,"getEvent",key);
                                    if(remaining)err="verification_failed";
                                }
                            }else if(desiredKind=="number" && !isEvent && cell){
                                switch_flexscript(cell,0);
                                cell.value=desired;
                                if(staged[14]==1)switch_flexscript(cell,1);
                            }else if(desiredKind=="script"){
                                if(!cell && isEvent)cell=function_s(ownerNode,"assertEventWithCode",key);
                                if(!cell || cell.up!=ownerNode.find(">variables") || cell.subnodes.length)
                                    err="unsupported_script";
                                else{
                                    cell.value=desired;
                                    switch_flexscript(cell,1);
                                    buildnodeflexscript(cell);
                                    if(cell.value!=desired || !switch_flexscript(cell,-1))err="verification_failed";
                                }
                            }else err="invalid_input";
                        }
                    }
                }
            }
        }
    }
    else
