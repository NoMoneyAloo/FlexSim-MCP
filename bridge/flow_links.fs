// Included inside the checked, stopped single-graph edit block of flow_build.fs.
int joining=op=="connect_process_flow_activities";
int cutting=op=="disconnect_process_flow_activities";
int redirect=op=="reconnect_process_flow_activities";
int srcRank=req["source_id"];
int dstRank=req["target_id"];
int newRank=dstRank;
if(redirect)newRank=req["new_target_id"];
int fromPort=req["port"];
string priorKind=req["edge_kind"];
int total=graph.subnodes.length;
if(srcRank<1 || dstRank<1 || newRank<1 || srcRank>total || dstRank>total || newRank>total)
    err="not_found";
else if(srcRank==newRank || srcRank==dstRank)err="flow_cycle";
else if(redirect && dstRank==newRank)err="already_connected";
if(err==""){
    Object src=graph.subnodes[srcRank];
    Object dst=graph.subnodes[dstRank];
    Object dest=graph.subnodes[newRank];
    treenode codeClass=activityLib.find("CustomCode");
    treenode labelClass=activityLib.find("AssignLabels");
    treenode decClass=activityLib.find("Decide");
    treenode waitClass=activityLib.find("Delay");
    treenode endClass=activityLib.find("Sink");
    treenode srcClass=classobject(src);
    treenode dstClass=classobject(dst);
    treenode newClass=classobject(dest);
    int branching=srcClass==decClass;
    if(src.name!=key || dst.name!=otherName || !srcClass || !dstClass || !newClass
        || srcClass.name!=req["source_type"] || dstClass.name!=req["target_type"]
        || (redirect && (dest.name!=req["new_target_name"] || newClass.name!=req["new_target_type"])))
        err="flow_changed";
    else if((!branching && srcClass!=labelClass && srcClass!=codeClass && srcClass!=waitClass && srcClass!=activityLib.find("InterArrivalSource"))
        || (dstClass!=labelClass && dstClass!=codeClass && dstClass!=decClass && dstClass!=waitClass && dstClass!=endClass)
        || (newClass!=labelClass && newClass!=codeClass && newClass!=decClass && newClass!=waitClass && newClass!=endClass))err="unsupported_activity";
    if(err=="" && (srcClass==labelClass || dstClass==labelClass || newClass==labelClass)){
        Array endpoints=[src,dst,dest];
        for(int k=1;k<=2+redirect;k++){
            treenode labelActivity=endpoints[k];
            if(classobject(labelActivity)!=labelClass)continue;
            // @flow_labels
            if(!managedLabel){err="unsupported_activity";break;}
        }
    }
    treenode nextLink=src.find(">variables/next");
    treenode prevLink=dst.find(">variables/prev");
    treenode newPrev=dest.find(">variables/prev");
    treenode outPorts=src.find(">connections/connectionsout");
    treenode inPorts=dst.find(">connections/connectionsin");
    treenode newInputs=dest.find(">connections/connectionsin");
    treenode pool=graph.find(">stats/connectors");
    if(err=="" && (!nextLink || !prevLink || !newPrev || nextLink.dataType!=3 || prevLink.dataType!=3
        || newPrev.dataType!=3 || !outPorts || !inPorts || !newInputs || !pool))err="unsupported_activity";
    if(err==""){
        int oldOut=outPorts.subnodes.length;
        int oldIn=inPorts.subnodes.length;
        int destIn=newInputs.subnodes.length;
        int oldNext=nextLink.value!=NULL;
        int oldPrev=prevLink.value!=NULL;
        int destPrev=newPrev.value!=NULL;
        if(oldOut+oldNext!=req["source_outputs"] || oldIn+oldPrev!=req["target_inputs"]
            || (redirect && destIn+destPrev!=req["new_target_inputs"])
            || oldOut!=src.outObjects.length || oldIn!=dst.inObjects.length || destIn!=dest.inObjects.length)
            err="flow_changed";
        else if((oldNext && (oldOut || branching)) || oldOut>1+branching)err="unsupported_outputs";
        else if(joining && (oldNext || oldOut>=1+branching || fromPort!=oldOut+1))err="already_connected";
        else if(!cutting && destPrev)err="already_connected";
        if(err=="" && !cutting){
            for(int i=1;i<=oldOut;i++)if(src.outObjects[i]==dest)err="already_connected";
            // Repeat reachability on the live graph. Another client can edit an
            // intermediate path between the paged snapshot and this request.
            Array workList=[dest];
            Array checkedRanks=[];
            for(int i=1;i<=total;i++)checkedRanks.push(0);
            for(int cursor=1;cursor<=workList.length && err=="";cursor++){
                treenode step=workList[cursor];
                if(!step || step.up!=graph || step.dataType!=4){err="unresolved_edge";break;}
                if(step==src){err="flow_cycle";break;}
                if(checkedRanks[step.rank])continue;
                checkedRanks[step.rank]=1;
                treenode following=step.find(">variables/next");
                if(following && following.value)workList.push(following.value);
                treenode downstream=step.find(">connections/connectionsout");
                if(downstream && downstream.subnodes.length){
                    Object currentStep=step;
                    if(currentStep.outObjects.length!=downstream.subnodes.length){err="unresolved_edge";break;}
                    for(int k=1;k<=downstream.subnodes.length;k++)workList.push(currentStep.outObjects[k]);
                }
            }
        }
        // Verify both ends and the connector reference before any topology change.
        treenode wire=NULL;
        treenode fromEnd=NULL;
        treenode toEnd=NULL;
        int wasPort=(!joining && priorKind=="port");
        if(err=="" && !joining){
            if(priorKind=="next"){
                if(dstClass==decClass || !oldNext || nextLink.value!=dst || prevLink.value!=src || oldIn || fromPort!=1)err="flow_changed";
            }else if(!wasPort || fromPort<1 || fromPort>oldOut || src.outObjects[fromPort]!=dst
                || oldPrev || !oldIn)err="flow_changed";
            else{
                fromEnd=outPorts.subnodes[fromPort];
                toEnd=fromEnd.value;
                if(!toEnd || toEnd.up!=inPorts || toEnd.value!=fromEnd || fromEnd.subnodes.length!=1
                    || fromEnd.first.dataType!=3)err="flow_changed";
                else{
                    wire=fromEnd.first.value;
                    if(!wire || wire.up!=pool || wire.dataType!=7 || !wire.find("fromBlock")
                        || !wire.find("toBlock") || !wire.find("fromCoupling") || !wire.find("toCouplingRef")
                        || wire.find("fromBlock").value!=src || wire.find("toBlock").value!=dst
                        || wire.find("fromCoupling").value!=fromEnd || wire.find("toCouplingRef").value!=toEnd)
                        err="flow_changed";
                    else if(wire.name.length || wire.subnodes.length!=10 || toEnd.subnodes.length
                        || !wire.find("titleObj") || !wire.find("titleObj2")
                        || !wire.find("lockedToMe") || !wire.find("points") || wire.find("titleObj").value
                        || wire.find("titleObj2").value || wire.find("lockedToMe").subnodes.length
                        || wire.find("points").subnodes.length)err="unsupported_connector";
                }
            }
        }
        int stack=(!cutting && !branching && newClass!=decClass && !destIn
            && fabs(src.location.x-dest.location.x)<0.001
            && fabs(src.location.y+src.size.y-dest.location.y)<0.001);
        int needWire=(!cutting && !stack && !wasPort);
        treenode sample=NULL;
        if(err=="" && needWire){
            // Only plain native connectors. Refuse unsupported templates before detaching a next link.
            for(int k=1;k<=flowFolder.subnodes.length && !sample;k++){
                treenode sourcePool=flowFolder.subnodes[k].find(">stats/connectors");
                if(!sourcePool)continue;
                for(int j=1;j<=sourcePool.subnodes.length;j++){
                    treenode base=sourcePool.subnodes[j];
                    if(base.dataType!=7 || base.name.length || base.subnodes.length!=10)continue;
                    if(!base.find("fromBlock") || !base.find("toBlock")
                        || !base.find("fromCoupling") || !base.find("toCouplingRef")
                        || !base.find("titleObj") || !base.find("titleObj2")
                        || !base.find("lockedToMe") || !base.find("points"))continue;
                    if(base.find("titleObj").value || base.find("titleObj2").value
                        || base.find("lockedToMe").subnodes.length || base.find("points").subnodes.length)continue;
                    sample=base;
                    break;
                }
            }
            if(!sample)err="connector_template_missing";
        }
        if(err=="" && needWire){
            wire=sample.copy(pool);
            if(!wire || wire.up!=pool)err="create_failed";
            else{
                wire.name="";
                wire.find("fromBlock").value=src;
                wire.find("toBlock").value=dest;
                createcoupling(outPorts,newInputs);
                if(outPorts.subnodes.length!=fromPort || newInputs.subnodes.length!=destIn+1)
                    err="verification_failed";
                else{
                    treenode wireRef=outPorts.last.subnodes.assert("ref",wire);
                    wireRef.name="";
                    wire.find("fromCoupling").value=outPorts.last;
                    wire.find("toCouplingRef").value=newInputs.last;
                }
            }
        }
        if(err=="" && !joining){
            if(!wasPort){
                nodebreak(nextLink);
                nodebreak(prevLink);
                if(nextLink.value || prevLink.value || nextLink.dataType!=3 || prevLink.dataType!=3)err="verification_failed";
            }else if(cutting || stack){
                int wireCount=pool.subnodes.length;
                wire.destroy();
                // Destroy one coupling end. FlexSim removes the other end automatically.
                fromEnd.destroy();
                if(outPorts.subnodes.length!=oldOut-1 || inPorts.subnodes.length!=oldIn-1
                    || pool.subnodes.length!=wireCount-1)err="verification_failed";
            }else{
                // Moving the input end keeps the original source rank and wire identity.
                toEnd.up=newInputs;
                wire.find("toBlock").value=dest;
                if(fromEnd.value!=toEnd || toEnd.value!=fromEnd || toEnd.up!=newInputs
                    || inPorts.subnodes.length!=oldIn-1 || wire.find("toCouplingRef").value!=toEnd)
                    err="verification_failed";
            }
        }
        if(err=="" && !cutting){
            if(stack){
                nextLink.value=dest;
                newPrev.value=src;
                if(nextLink.value!=dest || newPrev.value!=src)err="verification_failed";
            }else if(src.outObjects.length<fromPort || src.outObjects[fromPort]!=dest
                || dest.inObjects.length!=destIn+1 || dest.inObjects[destIn+1]!=src)
                err="verification_failed";
        }
    }
}
