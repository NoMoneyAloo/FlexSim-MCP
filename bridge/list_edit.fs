    if(op=="push_list_entry" || op=="remove_list_entry"){
        // Resolve only an exact global List. Process Flow can shadow it locally.
        treenode editLists=toolsRoot.find("GlobalLists");
        treenode editList=NULL;
        int listMatches=0;
        if(editLists){
            for(int li=1;li<=editLists.subnodes.length;li++){
                treenode candidateList=editLists.subnodes[li];
                if(candidateList.name==targetName){
                    editList=candidateList;
                    listMatches++;
                }
            }
        }
        if(!listMatches || targetName=="")err="not_found";
        else if(listMatches>1)err="ambiguous_name";
        else if(editList.dataType!=4 || !classobject(editList) || classobject(editList).name!="List")err="unsupported_resource";

        Variant editPartition=req["partition"];
        Variant editValue=req["value"];
        if(editPartition.type!=VAR_TYPE_NUMBER && editPartition.type!=VAR_TYPE_STRING)err="invalid_partition";
        if(editValue.type!=VAR_TYPE_NUMBER && editValue.type!=VAR_TYPE_STRING)err="invalid_value";
        // Both an object partition and an object value require a unique top-level object.
        if(err=="" && (otherName!="" || key!="")){
            int partMatches=0;
            int valueMatches=0;
            for(int oi=1;oi<=model().subnodes.length;oi++){
                treenode candidateObject=model().subnodes[oi];
                if(candidateObject.dataType!=4 || candidateObject==toolsRoot || candidateObject.name=="FlexsimModelFloor")continue;
                if(otherName!="" && candidateObject.name==otherName){
                    editPartition=candidateObject;
                    partMatches++;
                }
                if(key!="" && candidateObject.name==key){
                    editValue=candidateObject;
                    valueMatches++;
                }
            }
            if((otherName!="" && !partMatches) || (key!="" && !valueMatches))err="not_found";
            else if(partMatches>1 || valueMatches>1)err="ambiguous_name";
        }
        if(err==""){
            treenode editType=editList.find(">variables/listType");
            treenode editFields=editList.find(">variables/fields");
            if(!editType || editType.dataType!=2 || editType.value!="General"
                    || !editFields || editFields.subnodes.length)err="unsupported_list";
            if(key!=""){
                treenode itemObject=editValue;
                result["object_path"]=itemObject.getPath();
            }
        }
        if(err==""){
            List targetList=editList.as(List);
            int oldTotal=targetList.entries(editPartition).length;
            int editRank=req["rank"];
            int inserting=op=="push_list_entry";
            if(targetList.stats.backOrderContent.value || targetList.backOrders(editPartition).length)err="list_has_backorders";
            else if(oldTotal!=req["expected_total"] || targetList.stats.content.value!=req["prior_content"]
                    || Model.time!=req["prior_time"])err="list_changed";
            else if(editRank<1 || (inserting && editRank!=oldTotal+1) || (!inserting && editRank>oldTotal))err="invalid_rank";
            else if(inserting){
                targetList.push(editValue,editPartition);
            }else{
                Variant currentValue=targetList.entries(editPartition)[editRank].value;
                if(currentValue.type!=editValue.type || currentValue!=editValue)err="list_changed";
                else targetList.entries(editPartition)[editRank].remove();
            }
            if(err==""){
                result["total"]=targetList.entries(editPartition).length;
                result["content"]=targetList.stats.content.value;
            }
        }
    }
    else
