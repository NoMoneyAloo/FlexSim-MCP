    if(op=="create_global_list" || op=="rename_global_list" || op=="rename_group"){
        int groupChange=op=="rename_group";
        int newListOp=op=="create_global_list";
        treenode nameCatalog=toolsRoot.find("GlobalLists");
        string expectedClass="List";
        if(groupChange){
            nameCatalog=toolsRoot.find("Groups");
            expectedClass="Group";
        }
        if(getrunstate())err="simulation_running";
        else if(Model.time!=0)err="reset_required";
        else if(targetName=="" || (!newListOp && otherName==""))err="invalid_name";
        treenode namedResource=NULL;
        int originals=0;
        int conflicts=0;
        if(nameCatalog && err==""){
            for(int ni=1;ni<=nameCatalog.subnodes.length;ni++){
                treenode resourceAtRank=nameCatalog.subnodes[ni];
                if(resourceAtRank.name==targetName){
                    namedResource=resourceAtRank;
                    originals++;
                }
                if(resourceAtRank.name==otherName)conflicts++;
            }
        }
        if(err=="" && newListOp){
            if(originals)err="duplicate_name";
            else{
                namedResource=Tools.create("List");
                if(!namedResource)err="create_failed";
                else{
                    namedResource.name=targetName;
                    if(namedResource.name!=targetName || namedResource.up!=toolsRoot.find("GlobalLists"))
                        err="verification_failed";
                }
            }
        }else if(err==""){
            if(!originals)err="not_found";
            else if(originals!=1)err="ambiguous_name";
            else if(conflicts)err="duplicate_name";
            else if(namedResource.dataType!=4 || !classobject(namedResource)
                || classobject(namedResource).name!=expectedClass)err="unsupported_resource";
            else if(groupChange){
                if(namedResource.subnodes.length!=req["prior_count"])err="group_changed";
            }else{
                List renameList=namedResource.as(List);
                treenode priorType=namedResource.find(">variables/listType");
                treenode priorFields=namedResource.find(">variables/fields");
                if(!priorType || priorType.dataType!=2 || !priorFields)err="unsupported_list";
                else if(priorType.value!=req["prior_type"] || priorFields.subnodes.length!=req["prior_fields"]
                    || renameList.stats.content.value!=req["prior_count"]
                    || renameList.stats.backOrderContent.value!=req["prior_backorders"])err="list_changed";
            }
            if(err==""){
                namedResource.name=otherName;
                if(namedResource.name!=otherName || namedResource.up!=nameCatalog)err="verification_failed";
            }
        }
    }
    else
