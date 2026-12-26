    if(op=="create_group" || op=="add_group_member" || op=="remove_group_member"){
        // Only the direct members of one exact Group may change. No object is deleted.
        treenode groupFolder=toolsRoot.find("Groups");
        treenode groupTarget=NULL;
        int groupMatches=0;
        if(getrunstate())err="simulation_running";
        else if(Model.time!=0)err="reset_required";
        else if(targetName=="")err="invalid_name";
        if(groupFolder && err==""){
            for(int gi=1;gi<=groupFolder.subnodes.length;gi++){
                treenode nodeAtRank=groupFolder.subnodes[gi];
                if(nodeAtRank.name==targetName){
                    groupTarget=nodeAtRank;
                    groupMatches++;
                }
            }
        }
        if(err=="" && op=="create_group"){
            if(groupMatches)err="duplicate_name";
            else{
                treenode newGroup=Tools.create("Group");
                if(!newGroup)err="create_failed";
                else{
                    newGroup.name=targetName;
                    if(newGroup.name!=targetName || Tools.get("Group",targetName)!=newGroup)
                        err="verification_failed";
                }
            }
        }else if(err==""){
            if(!groupMatches)err="not_found";
            else if(groupMatches!=1)err="ambiguous_name";
            else if(groupTarget.dataType!=4 || !classobject(groupTarget)
                || classobject(groupTarget).name!="Group"
                || Tools.get("Group",targetName)!=groupTarget)err="unsupported_resource";
            treenode memberObj=NULL;
            int memberMatches=0;
            if(err==""){
                for(int oi=1;oi<=model().subnodes.length;oi++){
                    treenode candidate=model().subnodes[oi];
                    if(candidate.name==otherName){
                        memberMatches++;
                        memberObj=candidate;
                    }
                }
                if(!memberMatches)err="not_found";
                else if(memberMatches!=1)err="ambiguous_name";
                else if(otherName=="" || memberObj==toolsRoot || otherName=="FlexsimModelFloor"
                    || memberObj.dataType!=4 || !classobject(memberObj))err="unsupported_object";
                else if(memberObj.getPath()!=req["member_path"]
                    || classobject(memberObj).name!=req["member_type"])err="group_changed";
            }
            if(err==""){
                Group editGroup=Group(groupTarget.name);
                Array directPaths=[];
                int occurrences=0;
                for(int gi=1;gi<=editGroup.length;gi++){
                    treenode directMember=editGroup[gi];
                    if(!directMember){err="unresolved_member";break;}
                    directPaths.push(directMember.getPath());
                    if(directMember==memberObj)occurrences++;
                }
                if(err=="" && JSON.stringify(directPaths)!=JSON.stringify(req["prior"]))
                    err="group_changed";
                if(err=="" && op=="add_group_member"){
                    if(occurrences)err="duplicate_member";
                    else editGroup.addMember(memberObj);
                }else if(err==""){
                    if(occurrences!=1)err="member_missing_or_ambiguous";
                    else editGroup.removeMember(memberObj);
                }
            }
        }
    }
    else
