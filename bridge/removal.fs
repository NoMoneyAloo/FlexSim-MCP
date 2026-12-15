    if(op=="preview_remove" || op=="remove"){
        // Never clear the model tree. Enumerate direct children and reject the entire
        // operation if any intended target is unsafe before destroying the first.
        int clearAll=(key=="all" && targetName=="");
        int single=(key=="one" && targetName!="" && targetName!="Tools" && targetName!="FlexsimModelFloor");
        string ticket=req["ticket"];
        if((!single && !clearAll) || ticket.length!=64)err="invalid_removal_scope";
        if(getrunstate() || Model.time!=0)err="removal_requires_reset";
        else if(eventqty()!=0)err="pending_events";
        treenode permit=meta.subnodes.assert("removalTicket","");
        treenode expiry=permit.subnodes.assert("expires",0);
        treenode stamp=permit.subnodes.assert("snapshot","");
        treenode identities=permit.subnodes.assert("targets");
        if(op=="remove"){
            if(permit.value!=ticket || req["confirmed"]!=1 || realtime(0)>=expiry.value)err="invalid_confirmation";
            permit.value="";
        }
        Array ranks=[];
        Array expectedNames=[];
        Array targetRefs=[];
        Array details=[];
        Array tableNames=[];
        int foundFloor=0;
        treenode tableRoot=toolsRoot.find("GlobalTables");
        if(tableRoot)for(int k=1;k<=tableRoot.subnodes.length;k++)tableNames.push(tableRoot.subnodes[k].name);
        if(err=="") for(int k=1;k<=model().subnodes.length;k++){
            treenode n=model().subnodes[k];
            if(n==toolsRoot)continue;
            if(n.name=="FlexsimModelFloor"){
                foundFloor++;
                if(foundFloor>1)err="ambiguous_name";
                continue;
            }
            if(single && n.name!=targetName)continue;
            if(n.name=="" || n.name=="Tools" || n.dataType!=4 || !classobject(n)){err="unsupported_object";break;}
            Object candidate=n;
            string typeName=classobject(candidate).name;
            if(candidate.labels["MCP_StopMarker"] || candidate.labels["MCP_SourceExit"] ||
               candidate.labels["MCP_SinkEntry"] || candidate.labels["MCP_GridSupply"]){
                err="managed_object";break;
            }
            if(classobject(candidate).getPath()!="MAIN:/project/library/fixedresources/"+typeName ||
                (typeName!="Source" && typeName!="Queue" && typeName!="Processor" && typeName!="Sink")){
                err="unsupported_object";break;
            }
            if(candidate.inObjects.length || candidate.outObjects.length || candidate.centerObjects.length){
                err="connected_object";break;
            }
            if(candidate.subnodes.length || candidate.stats.content.value!=0){err="nonempty_object";break;}
            ranks.push(k);
            expectedNames.push(n.name);
            targetRefs.push(n);
            details.push([n.name,typeName,n.getPath(),candidate.location.x,candidate.location.y,candidate.location.z]);
        }
        if(err=="" && !ranks.length)err="not_found";
        if(err=="" && single && ranks.length!=1)err="ambiguous_name";
        if(err==""){
            string signature=JSON.stringify([revision.value,currentfile(),key,targetName,ranks,details,tableNames]);
            if(op=="preview_remove"){
                permit.value=ticket;
                expiry.value=realtime(0)+120;
                stamp.value=signature;
                identities.value=targetRefs;
                result["targets"]=details;
                result["tables"]=tableNames;
            }else{
                Array previousRefs=identities.value;
                if(stamp.value!=signature || previousRefs.length!=targetRefs.length)err="removal_changed";
                if(err=="")for(int k=1;k<=ranks.length;k++){
                    if(previousRefs[k]!=targetRefs[k]){err="removal_changed";break;}
                }
                if(err==""){
                    int oldCount=model().subnodes.length;
                    for(int k=ranks.length;k>=1;k--){
                        int index=ranks[k];
                        if(index>model().subnodes.length){err="removal_incomplete";break;}
                        treenode victim=model().subnodes[index];
                        if(victim!=targetRefs[k] || victim.name!=expectedNames[k] || victim==toolsRoot || victim.name=="FlexsimModelFloor"){
                            err="removal_incomplete";break;
                        }
                        victim.destroy();
                    }
                    if(model().subnodes.length!=oldCount-ranks.length || Model.find("Tools")!=toolsRoot)err="removal_incomplete";
                    if(err=="")result["removed"]=expectedNames;
                }
            }
        }
    }else
