    if(inspectOp){
        // Fixed schema, never look up a path or evaluate a script supplied by the caller.
        int pageStart=req["offset"];
        int pageSize=req["limit"];
        int countAll=0;
        int foundNames=0;
        int editParameter=(op=="set_model_parameter");
        int parameterMatches=0;
        treenode numericParameter=NULL;
        int numericType=0;
        Array pageRows=[];
        treenode catalog=NULL;
        if(op=="inspect_parameters" || editParameter)catalog=toolsRoot.find("ParameterTables");
        if(op=="inspect_groups")catalog=toolsRoot.find("Groups");
        if(op=="inspect_lists")catalog=toolsRoot.find("GlobalLists");
        if(op=="inspect_flows")catalog=toolsRoot.find("ProcessFlow");
        if(pageStart<0 || pageSize<1 || pageSize>100)err="invalid_page";
        if(editParameter){
            if(getrunstate())err="simulation_running";
            else if(Model.time!=0)err="reset_required";
            else if(targetName=="" || key=="" || pageStart!=0 || pageSize!=1)err="invalid_input";
        }
        if(catalog && err=="" && targetName!=""){
            for(int j=1;j<=catalog.subnodes.length;j++){
                if(catalog.subnodes[j].name==targetName)foundNames++;
            }
        }
        if(err=="" && targetName!=""){
            if(!foundNames)err="not_found";
            else if(foundNames>1)err="ambiguous_name";
            result["name"]=targetName;
        }
        if(catalog && err==""){
            for(int ci=1;ci<=catalog.subnodes.length;ci++){
                treenode resourceNode=catalog.subnodes[ci];
                // The native setter addresses models by parameter name across all tables.
                if(!editParameter && targetName!="" && resourceNode.name!=targetName)continue;
                if(resourceNode.dataType!=4 || !classobject(resourceNode)){err="unsupported_resource";break;}
                string resourceClass=classobject(resourceNode).name;
                if(op=="inspect_parameters" || editParameter){
                    if(resourceClass!="ParameterTable"){err="unsupported_resource";break;}
                    treenode parametersNode=resourceNode.find(">variables/parameters");
                    if(!parametersNode)continue;
                    for(int pi1=1;pi1<=parametersNode.subnodes.length;pi1++){
                        treenode paramRow=parametersNode.subnodes[pi1];
                        treenode paramName=paramRow.find("Name");
                        treenode xval=paramRow.find("Value");
                        treenode unitsNode=paramRow.find("Display Units");
                        // FlexSim localizes all four column names, including the default table.
                        // Only fall back for the known Name/Value/Units/Description layout.
                        if(!paramName && !xval && paramRow.subnodes.length==4
                            && paramRow.subnodes[1].dataType==2 && paramRow.subnodes[2].dataType==7
                            && paramRow.subnodes[3].dataType==2 && paramRow.subnodes[4].dataType==2
                            && paramRow.subnodes[2].find("type")){
                            paramName=paramRow.subnodes[1];
                            xval=paramRow.subnodes[2];
                            unitsNode=paramRow.subnodes[3];
                        }
                        if(!paramName || !xval || paramName.dataType!=2){err="unsupported_parameter";break;}
                        if(key!="" && paramName.value!=key)continue;
                        if(editParameter){
                            parameterMatches++;
                            if(resourceNode.name!=targetName)continue;
                        }
                        countAll++;
                        if(countAll<=pageStart || pageRows.length>=pageSize)continue;
                        Map attr;
                        attr["table"]=resourceNode.name;
                        attr["name"]=paramName.value;
                        attr["rank"]=pi1;
                        attr["status"]="unsupported";
                        if(unitsNode && unitsNode.dataType==2)attr["unit"]=unitsNode.value;
                        treenode typeNode=xval.find("type");
                        treenode formulaNode=xval.find("expression");
                        treenode proxyNode=xval.find("isProxy");
                        treenode refNode=xval.find("reference");
                        if(typeNode && typeNode.dataType==1){
                            int typeCode=typeNode.value;
                            attr["type_code"]=typeCode;
                            if(typeCode==1 || typeCode==2){
                                treenode lo=xval.find("lowerBound");
                                treenode hi=xval.find("upperBound");
                                if(lo && lo.dataType==1)attr["lower_bound"]=lo.value;
                                if(hi && hi.dataType==1)attr["upper_bound"]=hi.value;
                            }
                            if(xval.dataType==7 && (typeCode==1 || typeCode==2 || typeCode==4)
                                && formulaNode && formulaNode.dataType==0 && !formulaNode.subnodes.length
                                && proxyNode && proxyNode.dataType==1 && !proxyNode.value
                                && refNode && refNode.dataType==3){
                                // A stored (non-proxy) parameter can also reference a Group.
                                if(refNode.value){
                                    treenode referenced=refNode.value;
                                    attr["reference"]=referenced.getPath();
                                }
                                Variant stored=xval.value;
                                if(editParameter && stored.type==VAR_TYPE_NUMBER){
                                    numericParameter=xval;
                                    numericType=typeCode;
                                }
                                if(stored.type==VAR_TYPE_NUMBER || stored.type==VAR_TYPE_STRING){
                                    attr["status"]="ok";
                                    attr["value"]=stored;
                                }
                            }
                        }
                        pageRows.push(attr);
                    }
                    if(err!="")break;
                    continue;
                }
                if(targetName==""){
                    countAll++;
                    if(countAll<=pageStart || pageRows.length>=pageSize)continue;
                }
                Map summaryRow;
                summaryRow["name"]=resourceNode.name;
                if(op=="inspect_groups"){
                    if(resourceClass!="Group"){err="unsupported_resource";break;}
                    if(targetName=="")summaryRow["count"]=resourceNode.subnodes.length;
                    else{
                        Group direct=Group(resourceNode.name);
                        countAll=direct.length;
                        for(int j=pageStart+1;j<=countAll && pageRows.length<pageSize;j++){
                            treenode member=direct[j];
                            Map rec;
                            rec["rank"]=j;
                            rec["name"]="";
                            if(member){
                                rec["name"]=member.name;
                                rec["path"]=member.getPath();
                                if(member.dataType==4 && classobject(member))rec["type"]=classobject(member).name;
                            }else rec["unresolved"]=1;
                            pageRows.push(rec);
                        }
                    }
                }
                if(op=="inspect_lists"){
                    if(resourceClass!="List"){err="unsupported_resource";break;}
                    List globalList=resourceNode.as(List);
                    summaryRow["scope"]="global";
                    summaryRow["content"]=globalList.stats.content.value;
                    summaryRow["backorders"]=globalList.stats.backOrderContent.value;
                    treenode listTypeNode=resourceNode.find(">variables/listType");
                    if(listTypeNode && listTypeNode.dataType==2)summaryRow["type"]=listTypeNode.value;
                    treenode listFields=resourceNode.find(">variables/fields");
                    Array fieldNames=[];
                    if(listFields){
                        for(int j=1;j<=listFields.subnodes.length && j<=100;j++)
                            fieldNames.push(listFields.subnodes[j].name);
                        summaryRow["field_count"]=listFields.subnodes.length;
                    }
                    summaryRow["fields"]=fieldNames;
                    treenode partitionsNode=resourceNode.find(">variables/partitions");
                    if(partitionsNode)summaryRow["partition_count"]=partitionsNode.subnodes.length;
                    if(targetName!=""){
                        Variant partId=req["partition"];
                        if(partId.type!=VAR_TYPE_NUMBER && partId.type!=VAR_TYPE_STRING){err="invalid_partition";break;}
                        result["list"]=summaryRow;
                        if(otherName=="")result["partition"]=partId;
                        else{
                            // An object partition is keyed by the object itself, not its string name.
                            int objectCount=0;
                            treenode partitionObj=NULL;
                            for(int oi=1;oi<=model().subnodes.length;oi++){
                                treenode cand=model().subnodes[oi];
                                if(cand.dataType==4 && cand!=toolsRoot && cand.name==otherName){
                                    objectCount++;
                                    partitionObj=cand;
                                }
                            }
                            if(!objectCount){err="not_found";break;}
                            if(objectCount>1){err="ambiguous_name";break;}
                            partId=partitionObj;
                            result["partition_object"]=otherName;
                        }
                        result["partition_backorders"]=globalList.backOrders(partId).length;
                        countAll=globalList.entries(partId).length;
                        result["other_partitions_content"]=globalList.stats.content.value-countAll;
                        for(int j=pageStart+1;j<=countAll && pageRows.length<pageSize;j++){
                            Variant entryValue=globalList.entries(partId)[j].value;
                            Map rec;
                            rec["rank"]=j;
                            rec["kind"]="unsupported";
                            if(entryValue.type==VAR_TYPE_NUMBER || entryValue.type==VAR_TYPE_STRING){
                                rec["kind"]="scalar";
                                rec["value"]=entryValue;
                            }else if(entryValue.type==VAR_TYPE_NODE){
                                treenode linked=entryValue;
                                if(linked){
                                    rec["kind"]="node";
                                    rec["name"]=linked.name;
                                    rec["path"]=linked.getPath();
                                }
                            }
                            pageRows.push(rec);
                        }
                    }
                }
                if(op=="inspect_flows"){
                    if(resourceClass!="ProcessFlow"){err="unsupported_resource";break;}
                    if(targetName=="")summaryRow["node_count"]=resourceNode.subnodes.length;
                    else{
                        countAll=resourceNode.subnodes.length;
                        for(int j=pageStart+1;j<=countAll && pageRows.length<pageSize;j++){
                            treenode act=resourceNode.subnodes[j];
                            Map rec;
                            rec["id"]=j;
                            rec["name"]=act.name;
                            rec["type"]="Unknown";
                            Array edges=[];
                            if(act.dataType==4 && classobject(act)){
                                string activityType=classobject(act).name;
                                rec["type"]=activityType;
                                Object activityShape=act;
                                rec["x"]=activityShape.location.x;
                                rec["y"]=activityShape.location.y;
                                rec["height"]=activityShape.size.y;
                                if(activityType=="InterArrivalSource"){
                                    treenode gap=act.find(">variables/interArrivalTime");
                                    treenode firstArrival=act.find(">variables/arrivalAtTimeZero");
                                    if(gap && gap.dataType==1)rec["inter_arrival_time"]=gap.value;
                                    if(firstArrival && firstArrival.dataType==1)rec["arrival_at_time_zero"]=firstArrival.value;
                                }
                                if(activityType=="Delay" || activityType=="Sink" || activityType=="InterArrivalSource"){
                                    treenode activeInstances=act.find(">stats/instances");
                                    if(activeInstances && activeInstances.subnodes.length){
                                        int validCounts=1;
                                        double nHere=0;
                                        double nIn=0;
                                        for(int a1=1;a1<=activeInstances.subnodes.length;a1++){
                                            treenode block=activeInstances.subnodes[a1];
                                            treenode contents=block.find("content");
                                            treenode arrivals=block.find("input");
                                            if(!arrivals || arrivals.dataType!=7 ||
                                                (activityType=="Delay" && (!contents || contents.dataType!=7))){
                                                validCounts=0;
                                                break;
                                            }
                                            if(activityType=="Delay")nHere+=contents.value;
                                            nIn+=arrivals.value;
                                        }
                                        if(validCounts){
                                            if(activityType=="Delay")rec["token_count"]=nHere;
                                            rec["tokens_in"]=nIn;
                                        }
                                    }
                                }
                                if(activityType=="AssignLabels"){
                                    treenode labelActivity=act;
                                    // @flow_labels
                                    rec["label_managed"]=managedLabel;
                                    if(managedLabel){
                                        rec["label_name"]=labelKey.value;
                                        rec["label_value"]=labelNumber.value;
                                    }
                                }
                                if(activityType=="CustomCode"){
                                    treenode scriptContent=act.find(">variables/codeNode");
                                    rec["code_empty"]=(scriptContent && scriptContent.dataType==2
                                        && !scriptContent.subnodes.length && scriptContent.value=="");
                                }
                                if(activityType=="Decide"){
                                    treenode choice=act.find(">variables/decision");
                                    if(choice && choice.dataType==1 && !choice.subnodes.length){
                                        rec["decision_port"]=choice.value;
                                    }else if(choice && choice.dataType==2 && choice.value==labelDecisionCode
                                        && switch_flexscript(choice,-1) && choice.subnodes.length==3){
                                        treenode fieldName=choice.find("mcpLabel");
                                        treenode fieldValue=choice.find("mcpValue");
                                        treenode fieldPort=choice.find("mcpPort");
                                        if(fieldName && fieldName.dataType==2 && !fieldName.subnodes.length
                                            && fieldValue && fieldValue.dataType==1 && !fieldValue.subnodes.length
                                            && fieldPort && fieldPort.dataType==1 && !fieldPort.subnodes.length
                                            && (fieldPort.value==1 || fieldPort.value==2) && fabs(fieldValue.value)<=1e12){
                                            string decisionName=fieldName.value;
                                            if(decisionName.length<=64 && decisionName.search(/^[A-Za-z_][A-Za-z0-9_]*$/)==1
                                                && decisionName.search(/[^A-Za-z0-9_]/)==-1
                                                && !reservedTokenFields.includes("|"+decisionName.toLowerCase()+"|")){
                                                rec["decision_port"]=fieldPort.value;
                                                rec["decision_label"]=decisionName;
                                                rec["decision_value"]=fieldValue.value;
                                            }
                                        }
                                    }else if(choice && choice.dataType==2){
                                        // Recognize only the exact typed rule installed by the builder.
                                        treenode cut=choice.find("mcpTime");
                                        if(cut && cut.dataType==1 && cut.value>0 && cut.value<=1e9){
                                            string prefix="return Model.time < "+string.fromNum(cut.value,0);
                                            if(choice.value==prefix+" ? 1 : 2;")rec["decision_port"]=1;
                                            if(choice.value==prefix+" ? 2 : 1;")rec["decision_port"]=2;
                                            if(choice.value==prefix+" ? 1 : 2;" || choice.value==prefix+" ? 2 : 1;")
                                                rec["decision_time"]=cut.value;
                                        }
                                    }
                                }
                                if(activityType=="Delay"){
                                    treenode durationNode=act.find(">variables/delayTimeNode");
                                    rec["delay_kind"]="unsupported";
                                    if(durationNode && durationNode.dataType==1 && !durationNode.subnodes.length){
                                        rec["delay_kind"]="constant";
                                        rec["delay"]=durationNode.value;
                                    }else if(durationNode && durationNode.dataType==2)rec["delay_kind"]="expression";
                                }
                                treenode nextPtr=act.find(">variables/next");
                                if(nextPtr && nextPtr.dataType==3 && nextPtr.value){
                                    treenode dest=nextPtr.value;
                                    Map seqEdge;
                                    seqEdge["kind"]="next";
                                    if(dest.up==resourceNode)seqEdge["target"]=dest.rank;
                                    else seqEdge["target"]=nullvar;
                                    edges.push(seqEdge);
                                }
                                treenode outs=act.find(">connections/connectionsout");
                                if(outs && outs.subnodes.length){
                                    Object activityObj=act;
                                    for(int k=1;k<=outs.subnodes.length;k++){
                                        Map portEdge;
                                        portEdge["kind"]="port";
                                        portEdge["port"]=k;
                                        portEdge["target"]=nullvar;
                                        if(activityObj.outObjects.length>=k && activityObj.outObjects[k]){
                                            treenode dest=activityObj.outObjects[k];
                                            if(dest.up==resourceNode)portEdge["target"]=dest.rank;
                                        }
                                        edges.push(portEdge);
                                    }
                                }
                                if(activityType=="List"){
                                    treenode listRef=act.find(">variables/listRef");
                                    treenode listMode=act.find(">variables/type");
                                    rec["list_scope"]="unresolved";
                                    if(listRef && listRef.dataType==3 && listRef.value){
                                        treenode linked=listRef.value;
                                        if(linked.up==toolsRoot.find("GlobalLists")){
                                            rec["list_scope"]="global";
                                            rec["list_name"]=linked.name;
                                        }
                                    }else if(listMode && listMode.dataType==1 && listMode.value==1){
                                        rec["list_scope"]="local";
                                    }
                                }
                            }
                            rec["edges"]=edges;
                            pageRows.push(rec);
                        }
                    }
                }
                if(targetName=="")pageRows.push(summaryRow);
            }
        }
        if(err=="" && (op=="inspect_parameters" || editParameter) && key!=""){
            if(!countAll)err="not_found";
            if(countAll>1)err="ambiguous_name";
        }
        if(op=="set_model_parameter" && err==""){
            if(parameterMatches!=1)err="ambiguous_name";
            else if(!numericParameter)err="unsupported_parameter";
            else{
                Variant desired=req["value"];
                Variant prior=req["expected_value"];
                if(desired.type!=VAR_TYPE_NUMBER || prior.type!=VAR_TYPE_NUMBER)err="invalid_input";
                else if(numericParameter.value!=prior || req["type_code"]!=numericType)err="parameter_changed";
                else if(numericType==4){
                    if(desired!=0 && desired!=1)err="invalid_input";
                }else{
                    treenode lowerLimit=numericParameter.find("lowerBound");
                    treenode upperLimit=numericParameter.find("upperBound");
                    if(!lowerLimit || lowerLimit.dataType!=1 || !upperLimit || upperLimit.dataType!=1)
                        err="unsupported_parameter";
                    else if(desired<lowerLimit.value || desired>upperLimit.value
                        || (numericType==2 && floor(desired)!=desired))err="invalid_input";
                }
                if(err=="" && desired!=prior){
                    Model.parameters[key].value = desired;
                }
            }
        }
        if(!editParameter){
            result["total"]=countAll;
            result["items"]=pageRows;
        }
    }
    else
