    if(editFlow){
        treenode flowCatalog=toolsRoot.find("ProcessFlow");
        treenode flowRoot=NULL;
        int flowHits=0;
        int renameFlow=op=="rename_process_flow";
        if(Model.time!=0)err="reset_required";
        else if(!flowCatalog || !targetName.length)err="not_found";
        else{
            for(int fi=1;fi<=flowCatalog.subnodes.length;fi++){
                treenode rowFlow=flowCatalog.subnodes[fi];
                if(rowFlow.name==targetName){flowRoot=rowFlow;flowHits++;}
                if(renameFlow && rowFlow.name==otherName)err="duplicate_name";
            }
            if(!flowHits)err="not_found";
            else if(flowHits>1)err="ambiguous_name";
            else if(flowRoot.dataType!=4 || !classobject(flowRoot)
                || classobject(flowRoot).name!="ProcessFlow")err="unsupported_resource";
            else if(flowRoot.subnodes.length!=req["node_count"])err="flow_changed";
        }
        if(err=="" && renameFlow){
            if(!otherName.length)err="invalid_name";
            else flowRoot.name=otherName;
        }else if(err==""){
            int pos=req["node_id"];
            if(pos<1 || pos>flowRoot.subnodes.length)err="not_found";
            else{
                treenode activity=flowRoot.subnodes[pos];
                string expectedType=req["node_type"];
                if(activity.name!=key || activity.dataType!=4 || !classobject(activity)
                   || classobject(activity).name!=expectedType)err="flow_changed";
                else if(op=="rename_process_flow_node"){
                    if(!otherName.length || expectedType=="DisplayBlock")err="unsupported_activity";
                    if(expectedType=="AssignLabels"){
                        treenode labelActivity=activity;
                        // @flow_labels
                        if(!managedLabel)err="unsupported_activity";
                    }
                    for(int k=1;k<=flowRoot.subnodes.length;k++){
                        if(flowRoot.subnodes[k].name==otherName)err="duplicate_name";
                    }
                    if(err=="")activity.name=otherName;
                }else if(op=="set_process_flow_delay"){
                    treenode timing=activity.find(">variables/delayTimeNode");
                    Variant newDuration=req["delay"];
                    if(expectedType!="Delay" || !timing || timing.dataType!=1 || timing.subnodes.length)
                        err="unsupported_delay";
                    else if(newDuration.type!=VAR_TYPE_NUMBER || newDuration<0 || newDuration>1e12)err="invalid_input";
                    else if(timing.value!=req["expected_delay"])err="flow_changed";
                    else timing.value=newDuration;
                }else if(op=="swap_process_flow_outputs"){
                    treenode ports=activity.find(">connections/connectionsout");
                    Object decision=activity;
                    if(expectedType!="Decide" || !ports || ports.subnodes.length!=2
                        || decision.outObjects.length!=2)err="unsupported_outputs";
                    else{
                        treenode firstDest=decision.outObjects[1];
                        treenode secondDest=decision.outObjects[2];
                        if(!firstDest || !secondDest || firstDest==secondDest
                            || firstDest.up!=flowRoot || secondDest.up!=flowRoot
                            || firstDest.rank!=req["first_target"] || secondDest.rank!=req["second_target"])
                            err="flow_changed";
                        else swapnoderanks(ports,1,2);
                    }
                }
            }
        }
    }
    else
