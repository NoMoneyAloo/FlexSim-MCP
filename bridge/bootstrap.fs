// The launcher substitutes only deployment constants. No MCP input is code.
string folder="__FOLDER__/";
if (daemonstate(3)) {
    if(fileopen(folder+"error.txt","w")){ fpt("ticker_busy"); fileclose(); }
    return 0;
}
if(!fileopen(folder+"worker.fs","r"))return 0;
string codeText="";
while(!endoffile())codeText+=filereadline()+"\n";
fileclose();
treenode worker=views().subnodes.assert("FlexSimMCPWorker");
worker.value=codeText;
switch_flexscript(worker,1);
buildnodeflexscript(worker);
setticker(worker,12);
if(fileopen(folder+"ready.txt","w")){fpt("installed");fileclose();}
return 0;
